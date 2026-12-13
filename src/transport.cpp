#ifdef __QNXNTO__
#ifndef _QNX_SOURCE
#define _QNX_SOURCE
#endif
#endif
#include "transport.hpp"
#include "watchdog_latch.hpp"
#include <atomic>
#include <chrono>
#include <stdexcept>
#include <thread>
#include <type_traits>
#ifdef __QNXNTO__
#include <cerrno>
#include <cstdlib>
#include <cstring>
#include <future>
#include <process.h>
#include <pthread.h>
#include <sched.h>
#include <sys/dispatch.h>
#include <sys/neutrino.h>
#include <time.h>
#include <unistd.h>
#endif

namespace tradert {
static_assert(std::is_trivially_copyable<Order>::value, "Order must be trivially copyable for QNX MsgSend/MsgReceive");
static_assert(std::is_trivially_copyable<Result>::value, "Result must be trivially copyable for QNX MsgReply");
static_assert(std::is_trivially_copyable<IpcRequest>::value, "IpcRequest must be trivially copyable for QNX MsgSend/MsgReceive");

const char* outcome_class_name(OutcomeClass c) {
    switch (c) {
        case OutcomeClass::ConfirmedExecution: return "CONFIRMED_EXECUTION";
        case OutcomeClass::ConfirmedRejection: return "CONFIRMED_REJECTION";
        case OutcomeClass::UnknownOutcome: return "UNKNOWN_OUTCOME";
        case OutcomeClass::ServiceUnavailable: return "SERVICE_UNAVAILABLE";
    }
    return "UNKNOWN_OUTCOME";
}

const char* sched_policy_name(SchedPolicy p) {
    switch (p) {
        case SchedPolicy::Default: return "default";
        case SchedPolicy::Fifo: return "fifo";
        case SchedPolicy::Rr: return "rr";
    }
    return "default";
}

const char* sched_scope_name(SchedScope s) {
    switch (s) {
        case SchedScope::Server: return "server";
        case SchedScope::Client: return "client";
        case SchedScope::Both: return "both";
    }
    return "server";
}

SchedPolicy parse_sched_policy(const std::string& s) {
    if (s == "default") return SchedPolicy::Default;
    if (s == "fifo") return SchedPolicy::Fifo;
    if (s == "rr") return SchedPolicy::Rr;
    throw std::runtime_error("Invalid sched policy (expected default|fifo|rr): " + s);
}

SchedScope parse_sched_scope(const std::string& s) {
    if (s == "server") return SchedScope::Server;
    if (s == "client") return SchedScope::Client;
    if (s == "both") return SchedScope::Both;
    throw std::runtime_error("Invalid sched scope (expected server|client|both): " + s);
}

static void validate_sched_config(const SchedConfig& sc) {
    if (sc.ipc_timeout_ms < 0 || sc.ipc_timeout_ms > max_ipc_timeout_ms)
        throw std::runtime_error("Invalid ipc_timeout_ms (allowed 0..30000)");
    if (sc.policy == SchedPolicy::Default && sc.priority == -1) return;
    if (sc.priority != -1 && (sc.priority < 1 || sc.priority > max_safe_sched_priority)) {
        throw std::runtime_error("Invalid sched priority (safe bounded range 1..31)");
    }
    if (sc.policy != SchedPolicy::Default && sc.priority == -1) {
        throw std::runtime_error("Explicit --sched-priority (1..31) required with --sched-policy fifo|rr");
    }
}

class Direct final : public Transport {
    Engine engine_;
    SchedReport report_;
    std::int64_t timeout_ms_ = 0;
    std::int64_t next_delay_ms_ = 0;
    std::int64_t next_hang_ms_ = 0;
    bool hang_after_exec_ = false;
    bool uncertain_halted_ = false;
    std::string latch_file_;
public:
    explicit Direct(Limits l, const SchedConfig& sc)
        : engine_(l, sc.dedup_window), timeout_ms_(sc.ipc_timeout_ms), latch_file_(sc.latch_file) {
        validate_sched_config(sc);
        if (sc.policy != SchedPolicy::Default || sc.priority != -1) {
            throw std::runtime_error("QNX priority scheduling is only supported in native QNX mode");
        }
        if (sc.initial_position != 0) engine_.restore_position(sc.initial_position);
        for (auto id : sc.initial_committed_ids) engine_.seed_committed_id(id);
        report_.scope = sched_scope_name(sc.scope);
        report_.fixed_priority = sc.fixed_priority;
        report_.note = "direct mode uses default OS thread scheduling";
    }
    void inject_delay_ms(std::int64_t delay_ms) override {
        if (delay_ms < 0 || delay_ms > 5000) throw std::runtime_error("Delay out of bounds (0..5000 ms)");
        next_delay_ms_ = delay_ms;
    }
    void inject_hang_ms(std::int64_t hang_ms, bool after_exec = false) override {
        if (hang_ms < 0 || hang_ms > 10000) throw std::runtime_error("Hang out of bounds (0..10000 ms)");
        next_hang_ms_ = hang_ms;
        hang_after_exec_ = after_exec;
    }
    bool uncertain_halted() const noexcept override { return uncertain_halted_; }
    SubmitOutcome submit_checked(const Order& o) override {
        if (WatchdogLatch::is_halted(latch_file_)) {
            return SubmitOutcome{
                Result{Reason::KillSwitch, 0, engine_.position()},
                OutcomeClass::ServiceUnavailable,
                "Watchdog safety latch engaged (HALTED_SAFE); order refused fail-closed"
            };
        }
        if (uncertain_halted_) {
            return SubmitOutcome{
                Result{Reason::KillSwitch, 0, engine_.position()},
                OutcomeClass::ServiceUnavailable,
                "Transport halted fail-closed after uncertain outcome"
            };
        }
        if (next_hang_ms_ > 0 && !hang_after_exec_) {
            const auto h = next_hang_ms_;
            next_hang_ms_ = 0;
            if (timeout_ms_ > 0 && h > timeout_ms_) {
                std::this_thread::sleep_for(std::chrono::milliseconds(timeout_ms_));
                uncertain_halted_ = true;
                return SubmitOutcome{
                    Result{Reason::Invalid, 0, 0},
                    OutcomeClass::UnknownOutcome,
                    "Simulated timeout before execution (" + std::to_string(timeout_ms_) + " ms); fail-closed"
                };
            }
            std::this_thread::sleep_for(std::chrono::milliseconds(h));
        }
        if (next_delay_ms_ > 0) {
            const auto d = next_delay_ms_;
            next_delay_ms_ = 0;
            std::this_thread::sleep_for(std::chrono::milliseconds(d));
        }
        auto r = engine_.process(o);
        if (next_hang_ms_ > 0 && hang_after_exec_) {
            const auto h = next_hang_ms_;
            next_hang_ms_ = 0;
            hang_after_exec_ = false;
            if (timeout_ms_ > 0 && h > timeout_ms_) {
                std::this_thread::sleep_for(std::chrono::milliseconds(timeout_ms_));
                uncertain_halted_ = true;
                return SubmitOutcome{
                    Result{Reason::Invalid, 0, 0},
                    OutcomeClass::UnknownOutcome,
                    "Simulated timeout after execution before reply (" + std::to_string(timeout_ms_) + " ms); server state unknown; fail-closed"
                };
            }
            std::this_thread::sleep_for(std::chrono::milliseconds(h));
        }
        return SubmitOutcome{
            r,
            r.reason == Reason::Filled ? OutcomeClass::ConfirmedExecution : OutcomeClass::ConfirmedRejection,
            ""
        };
    }
    Result submit(const Order& o) override {
        auto out = submit_checked(o);
        if (out.outcome == OutcomeClass::UnknownOutcome || out.outcome == OutcomeClass::ServiceUnavailable)
            throw std::runtime_error(out.detail);
        return out.result;
    }
    void set_kill_switch(bool active) override {
        if (active) engine_.activate_kill_switch();
        else engine_.recover_kill_switch();
    }
    SchedReport sched_report() const override { return report_; }
};

#ifdef __QNXNTO__
static std::string posix_policy_name(int pol) {
    switch (pol) {
        case SCHED_FIFO: return "fifo";
        case SCHED_RR: return "rr";
        case SCHED_OTHER: return "other";
        default: return "policy_" + std::to_string(pol);
    }
}

static void apply_thread_sched(const SchedConfig& sc, bool should_apply,
                               std::string& eff_pol_out, int& eff_prio_out, bool& applied_out,
                               int* orig_pol = nullptr, struct sched_param* orig_param = nullptr) {
    int cur_pol = 0;
    struct sched_param cur_param{};
    if (pthread_getschedparam(pthread_self(), &cur_pol, &cur_param) != 0) {
        throw std::runtime_error(std::string("pthread_getschedparam failed: ") + std::strerror(errno));
    }
    if (orig_pol) *orig_pol = cur_pol;
    if (orig_param) *orig_param = cur_param;

    if (should_apply && (sc.policy != SchedPolicy::Default || sc.priority != -1)) {
        int target_pol = cur_pol;
        if (sc.policy == SchedPolicy::Fifo) target_pol = SCHED_FIFO;
        else if (sc.policy == SchedPolicy::Rr) target_pol = SCHED_RR;

        int pmin = sched_get_priority_min(target_pol);
        int pmax = sched_get_priority_max(target_pol);
        int target_prio = sc.priority;
        if (target_prio < pmin || target_prio > pmax || target_prio > max_safe_sched_priority) {
            throw std::runtime_error("Requested priority out of safe QNX bounds");
        }
        struct sched_param target_param{};
        target_param.sched_priority = target_prio;
        int rc = pthread_setschedparam(pthread_self(), target_pol, &target_param);
        if (rc != 0) {
            throw std::runtime_error(std::string("pthread_setschedparam failed (rc=") +
                                     std::to_string(rc) + ", " + std::strerror(rc) + ")");
        }
        int eff_pol = 0;
        struct sched_param eff_param{};
        if (pthread_getschedparam(pthread_self(), &eff_pol, &eff_param) != 0) {
            throw std::runtime_error("pthread_getschedparam verification failed");
        }
        eff_pol_out = posix_policy_name(eff_pol);
        eff_prio_out = eff_param.sched_priority;
        if (eff_pol != target_pol || eff_param.sched_priority != target_prio) {
            throw std::runtime_error("Effective QNX scheduling did not match requested policy/priority");
        }
        applied_out = true;
    } else {
        eff_pol_out = posix_policy_name(cur_pol);
        eff_prio_out = cur_param.sched_priority;
        applied_out = false;
    }
}

static int timed_msgsend(int coid, const IpcRequest& req, Result& reply, std::int64_t timeout_ms) {
    if (timeout_ms > 0) {
        uint64_t ns = static_cast<uint64_t>(timeout_ms) * 1000000ULL;
        if (TimerTimeout(CLOCK_MONOTONIC, _NTO_TIMEOUT_SEND | _NTO_TIMEOUT_REPLY, nullptr, &ns, nullptr) < 0) {
            return -1;
        }
    }
    return MsgSend(coid, &req, sizeof(req), &reply, sizeof(reply));
}

// Native synchronous IPC; supports _NTO_CHF_FIXED_PRIORITY (FR-36), _NTO_CHF_UNBLOCK & TimerTimeout (FR-35).
class Native final : public Transport {
    union RecvBuf {
        struct _pulse pulse;
        IpcRequest req;
    };

    int chid_ = -1, coid_ = -1;
    std::thread worker_;
    Engine engine_;
    SchedReport report_;
    std::int64_t timeout_ms_ = 0;
    bool uncertain_halted_ = false;
    std::string latch_file_;
    std::atomic<int> obs_prio_min_{999};
    std::atomic<int> obs_prio_max_{-1};
    bool restore_client_ = false;
    int orig_client_pol_ = 0;
    struct sched_param orig_client_param_{};

    void serve(const SchedConfig& sc, std::promise<SchedReport> init_promise) {
        try {
            SchedReport rep;
            rep.requested_policy = sched_policy_name(sc.policy);
            rep.requested_priority = sc.priority;
            rep.scope = sched_scope_name(sc.scope);
            rep.fixed_priority = sc.fixed_priority;
            const bool apply_srv = (sc.scope == SchedScope::Server || sc.scope == SchedScope::Both);
            apply_thread_sched(sc, apply_srv, rep.effective_policy, rep.effective_priority, rep.applied);
            rep.note = sc.fixed_priority
                ? "QNX server channel with _NTO_CHF_FIXED_PRIORITY (priority inheritance disabled)"
                : (rep.applied ? "verified QNX server thread scheduling applied" : "default QNX server thread scheduling");
            init_promise.set_value(rep);
        } catch (...) {
            init_promise.set_exception(std::current_exception());
            return;
        }

        std::int64_t pending_delay_ms = 0;
        std::int64_t pending_hang_ms = 0;
        std::uint64_t msg_count = 0;

        for (;;) {
            RecvBuf buf{};
            int rcvid = MsgReceive(chid_, &buf, sizeof(buf), nullptr);
            if (rcvid < 0) {
                if (errno == EINTR) continue;
                std::abort();
            }
            if (rcvid == 0) {
                // FR-35: explicit QNX unblock-channel semantics
                if (buf.pulse.code == _PULSE_CODE_UNBLOCK) {
                    MsgError(buf.pulse.value.sival_int, ETIMEDOUT);
                }
                continue;
            }
            const auto& req = buf.req;
            if (req.cmd == IpcCmd::Shutdown) {
                Result stop{Reason::Invalid, 0, engine_.position()};
                if (MsgReply(rcvid, 0, &stop, sizeof(stop)) < 0 && errno != ESRCH) std::abort();
                return;
            }
            if (req.cmd == IpcCmd::Heartbeat) {
                Result hb{engine_.kill_switch_active() ? Reason::KillSwitch : Reason::Filled, 0, engine_.position()};
                MsgReply(rcvid, 0, &hb, sizeof(hb));
                continue;
            }
            if (req.cmd == IpcCmd::InjectDelay) {
                pending_delay_ms = req.order.ts_ms;
                Result ack{Reason::Filled, 0, engine_.position()};
                MsgReply(rcvid, 0, &ack, sizeof(ack));
                continue;
            }
            if (req.cmd == IpcCmd::InjectHang) {
                pending_hang_ms = req.order.ts_ms;
                Result ack{Reason::Filled, 0, engine_.position()};
                MsgReply(rcvid, 0, &ack, sizeof(ack));
                continue;
            }
            if (req.cmd == IpcCmd::KillSwitchOn) {
                engine_.activate_kill_switch();
                Result ack{Reason::KillSwitch, 0, engine_.position()};
                MsgReply(rcvid, 0, &ack, sizeof(ack));
                continue;
            }
            if (req.cmd == IpcCmd::KillSwitchOff) {
                engine_.recover_kill_switch();
                Result ack{Reason::Filled, 0, engine_.position()};
                MsgReply(rcvid, 0, &ack, sizeof(ack));
                continue;
            }

            // FR-36: sample effective server priority DURING active message processing
            if ((msg_count++ & 1023ULL) == 0ULL) {
                int p = 0;
                struct sched_param sp{};
                if (pthread_getschedparam(pthread_self(), &p, &sp) == 0) {
                    int pr = sp.sched_priority;
                    int cur_min = obs_prio_min_.load(std::memory_order_relaxed);
                    while (pr < cur_min && !obs_prio_min_.compare_exchange_weak(cur_min, pr, std::memory_order_relaxed)) {}
                    int cur_max = obs_prio_max_.load(std::memory_order_relaxed);
                    while (pr > cur_max && !obs_prio_max_.compare_exchange_weak(cur_max, pr, std::memory_order_relaxed)) {}
                }
            }

            if (pending_hang_ms > 0) {
                auto h = pending_hang_ms;
                pending_hang_ms = 0;
                std::this_thread::sleep_for(std::chrono::milliseconds(h));
            }
            if (pending_delay_ms > 0) {
                auto d = pending_delay_ms;
                pending_delay_ms = 0;
                std::this_thread::sleep_for(std::chrono::milliseconds(d));
            }

            auto result = engine_.process(req.order);
            if (MsgReply(rcvid, 0, &result, sizeof(result)) < 0) {
                // ESRCH is expected if client already unblocked via TimerTimeout
                if (errno != ESRCH) std::abort();
            }
        }
    }
public:
    explicit Native(Limits l, const SchedConfig& sc)
        : engine_(l, sc.dedup_window), timeout_ms_(sc.ipc_timeout_ms), latch_file_(sc.latch_file) {
        validate_sched_config(sc);
        if (sc.initial_position != 0) engine_.restore_position(sc.initial_position);
        for (auto id : sc.initial_committed_ids) engine_.seed_committed_id(id);
        // Omit _NTO_CHF_UNBLOCK intentionally: with _NTO_CHF_UNBLOCK, a hung server blocks TimerTimeout
        // until it returns to MsgReceive. Without it, TimerTimeout unblocks the client immediately at
        // ETIMEDOUT and any late server MsgReply receives ESRCH (handled cleanly above).
        unsigned flags = sc.fixed_priority ? _NTO_CHF_FIXED_PRIORITY : 0u;
        chid_ = ChannelCreate(flags);
        if (chid_ < 0) throw std::runtime_error("ChannelCreate failed");
        coid_ = ConnectAttach(0, 0, chid_, _NTO_SIDE_CHANNEL, 0);
        if (coid_ < 0) {
            ChannelDestroy(chid_);
            chid_ = -1;
            throw std::runtime_error("ConnectAttach failed");
        }
        std::promise<SchedReport> init_promise;
        auto init_future = init_promise.get_future();
        try {
            worker_ = std::thread([this, sc, p = std::move(init_promise)]() mutable {
                serve(sc, std::move(p));
            });
            report_ = init_future.get();
            const bool apply_cli = (sc.scope == SchedScope::Client || sc.scope == SchedScope::Both);
            apply_thread_sched(sc, apply_cli,
                               report_.client_effective_policy, report_.client_effective_priority, report_.client_applied,
                               &orig_client_pol_, &orig_client_param_);
            restore_client_ = report_.client_applied;
        } catch (...) {
            if (worker_.joinable()) {
                IpcRequest stop{IpcCmd::Shutdown, Order{}};
                Result r{};
                MsgSend(coid_, &stop, sizeof(stop), &r, sizeof(r));
                worker_.join();
            }
            ConnectDetach(coid_);
            ChannelDestroy(chid_);
            coid_ = -1;
            chid_ = -1;
            throw;
        }
    }
    void inject_delay_ms(std::int64_t delay_ms) override {
        IpcRequest req{IpcCmd::InjectDelay, Order{0, delay_ms, 0, 0, 0, 0}};
        Result r{};
        if (timed_msgsend(coid_, req, r, timeout_ms_) < 0)
            throw std::runtime_error("InjectDelay MsgSend failed");
    }
    void inject_hang_ms(std::int64_t hang_ms, bool after_exec = false) override {
        IpcRequest req{IpcCmd::InjectHang, Order{after_exec ? 1 : 0, hang_ms, 0, 0, 0, 0}};
        Result r{};
        if (timed_msgsend(coid_, req, r, timeout_ms_) < 0)
            throw std::runtime_error("InjectHang MsgSend failed");
    }
    bool uncertain_halted() const noexcept override { return uncertain_halted_; }
    SubmitOutcome submit_checked(const Order& o) override {
        if (WatchdogLatch::is_halted(latch_file_)) {
            return SubmitOutcome{
                Result{Reason::KillSwitch, 0, 0},
                OutcomeClass::ServiceUnavailable,
                "Watchdog safety latch engaged (HALTED_SAFE); order refused fail-closed"
            };
        }
        if (uncertain_halted_) {
            return SubmitOutcome{
                Result{Reason::KillSwitch, 0, 0},
                OutcomeClass::ServiceUnavailable,
                "Fail-closed: halted after prior uncertain IPC outcome (no automatic retry)"
            };
        }
        IpcRequest req{IpcCmd::Order, o};
        Result r{};
        if (timed_msgsend(coid_, req, r, timeout_ms_) < 0) {
            int err = errno;
            uncertain_halted_ = true;
            if (err == ETIMEDOUT) {
                return SubmitOutcome{
                    Result{Reason::Invalid, 0, 0},
                    OutcomeClass::UnknownOutcome,
                    "QNX TimerTimeout expired (ETIMEDOUT); execution outcome unknown; halted fail-closed"
                };
            }
            return SubmitOutcome{
                Result{Reason::Invalid, 0, 0},
                OutcomeClass::ServiceUnavailable,
                std::string("QNX MsgSend failed (fail-closed): ") + std::strerror(err)
            };
        }
        return SubmitOutcome{
            r,
            r.reason == Reason::Filled ? OutcomeClass::ConfirmedExecution : OutcomeClass::ConfirmedRejection,
            ""
        };
    }
    Result submit(const Order& o) override {
        auto out = submit_checked(o);
        if (out.outcome == OutcomeClass::UnknownOutcome || out.outcome == OutcomeClass::ServiceUnavailable)
            throw std::runtime_error(out.detail);
        return out.result;
    }
    void set_kill_switch(bool active) override {
        IpcRequest req{active ? IpcCmd::KillSwitchOn : IpcCmd::KillSwitchOff, Order{}};
        Result r{};
        if (timed_msgsend(coid_, req, r, timeout_ms_) < 0)
            throw std::runtime_error("MsgSend kill_switch failed");
    }
    SchedReport sched_report() const override {
        SchedReport rep = report_;
        int mn = obs_prio_min_.load(std::memory_order_relaxed);
        int mx = obs_prio_max_.load(std::memory_order_relaxed);
        if (mx >= 0) {
            rep.observed_server_prio_min = mn;
            rep.observed_server_prio_max = mx;
        }
        return rep;
    }
    ~Native() override {
        if (restore_client_) {
            pthread_setschedparam(pthread_self(), orig_client_pol_, &orig_client_param_);
        }
        if (worker_.joinable()) {
            IpcRequest stop{IpcCmd::Shutdown, Order{}};
            Result r{};
            if (MsgSend(coid_, &stop, sizeof(stop), &r, sizeof(r)) < 0) std::abort();
            worker_.join();
        }
        if (coid_ >= 0) ConnectDetach(coid_);
        if (chid_ >= 0) ChannelDestroy(chid_);
    }
};

// FR-29 & FR-35: Separate-process QNX risk service client with TimerTimeout & fail-closed semantics.
class NativeProc final : public Transport {
    int coid_ = -1;
    std::int64_t timeout_ms_ = 0;
    bool uncertain_halted_ = false;
    std::string latch_file_;
    SchedReport report_;
    bool restore_client_ = false;
    int orig_client_pol_ = 0;
    struct sched_param orig_client_param_{};
public:
    NativeProc(const std::string& service_name, const SchedConfig& sc)
        : timeout_ms_(sc.ipc_timeout_ms), latch_file_(sc.latch_file) {
        validate_sched_config(sc);
        coid_ = name_open(service_name.c_str(), 0);
        if (coid_ < 0) {
            throw std::runtime_error("Fail-closed: cannot connect to QNX risk service '" + service_name + "': " + std::strerror(errno));
        }
        report_.requested_policy = sched_policy_name(sc.policy);
        report_.requested_priority = sc.priority;
        report_.scope = sched_scope_name(sc.scope);
        report_.fixed_priority = sc.fixed_priority;
        report_.effective_policy = "external_process";
        report_.effective_priority = -1;
        report_.applied = false;
        const bool apply_cli = (sc.scope == SchedScope::Client || sc.scope == SchedScope::Both);
        apply_thread_sched(sc, apply_cli,
                           report_.client_effective_policy, report_.client_effective_priority, report_.client_applied,
                           &orig_client_pol_, &orig_client_param_);
        restore_client_ = report_.client_applied;
        report_.note = "separate-process QNX risk service (" + service_name + "); fail-closed on IPC/timeout error";
    }
    void inject_delay_ms(std::int64_t delay_ms) override {
        IpcRequest req{IpcCmd::InjectDelay, Order{0, delay_ms, 0, 0, 0, 0}};
        Result r{};
        if (timed_msgsend(coid_, req, r, timeout_ms_) < 0)
            throw std::runtime_error("InjectDelay failed on risk service");
    }
    void inject_hang_ms(std::int64_t hang_ms, bool after_exec = false) override {
        IpcRequest req{IpcCmd::InjectHang, Order{after_exec ? 1 : 0, hang_ms, 0, 0, 0, 0}};
        Result r{};
        if (timed_msgsend(coid_, req, r, timeout_ms_) < 0)
            throw std::runtime_error("InjectHang failed on risk service");
    }
    bool uncertain_halted() const noexcept override { return uncertain_halted_; }
    SubmitOutcome submit_checked(const Order& o) override {
        if (WatchdogLatch::is_halted(latch_file_)) {
            return SubmitOutcome{
                Result{Reason::KillSwitch, 0, 0},
                OutcomeClass::ServiceUnavailable,
                "Watchdog safety latch engaged (HALTED_SAFE); order refused fail-closed"
            };
        }
        if (uncertain_halted_) {
            return SubmitOutcome{
                Result{Reason::KillSwitch, 0, 0},
                OutcomeClass::ServiceUnavailable,
                "Risk service failed closed; refusing new orders"
            };
        }
        IpcRequest req{IpcCmd::Order, o};
        Result r{};
        if (timed_msgsend(coid_, req, r, timeout_ms_) < 0) {
            int err = errno;
            uncertain_halted_ = true;
            if (err == ETIMEDOUT) {
                return SubmitOutcome{
                    Result{Reason::Invalid, 0, 0},
                    OutcomeClass::UnknownOutcome,
                    "Separate-process QNX TimerTimeout expired (ETIMEDOUT); outcome unknown; fail-closed"
                };
            }
            return SubmitOutcome{
                Result{Reason::Invalid, 0, 0},
                OutcomeClass::ServiceUnavailable,
                std::string("Risk service unavailable (fail-closed): ") + std::strerror(err)
            };
        }
        return SubmitOutcome{
            r,
            r.reason == Reason::Filled ? OutcomeClass::ConfirmedExecution : OutcomeClass::ConfirmedRejection,
            ""
        };
    }
    Result submit(const Order& o) override {
        auto out = submit_checked(o);
        if (out.outcome == OutcomeClass::UnknownOutcome || out.outcome == OutcomeClass::ServiceUnavailable)
            throw std::runtime_error(out.detail);
        return out.result;
    }
    void set_kill_switch(bool active) override {
        if (uncertain_halted_) throw std::runtime_error("Risk service failed closed");
        IpcRequest req{active ? IpcCmd::KillSwitchOn : IpcCmd::KillSwitchOff, Order{}};
        Result r{};
        if (timed_msgsend(coid_, req, r, timeout_ms_) < 0) {
            uncertain_halted_ = true;
            throw std::runtime_error(std::string("Risk service unavailable during kill_switch (fail-closed): ") + std::strerror(errno));
        }
    }
    SchedReport sched_report() const override { return report_; }
    ~NativeProc() override {
        if (restore_client_) {
            pthread_setschedparam(pthread_self(), orig_client_pol_, &orig_client_param_);
        }
        if (coid_ >= 0) name_close(coid_);
    }
};
#endif

std::unique_ptr<Transport> make_transport(bool native, Limits l, const SchedConfig& sc) {
#ifdef __QNXNTO__
    if (native) return std::make_unique<Native>(l, sc);
#else
    if (native) throw std::runtime_error("Native QNX IPC is not available on this host");
#endif
    return std::make_unique<Direct>(l, sc);
}

std::unique_ptr<Transport> make_proc_transport(const std::string& service_name, const SchedConfig& sc) {
#ifdef __QNXNTO__
    return std::make_unique<NativeProc>(service_name, sc);
#else
    (void)service_name;
    (void)sc;
    throw std::runtime_error("Separate-process QNX IPC (native-proc) is not available on this host");
#endif
}

bool native_available() {
#ifdef __QNXNTO__
    return true;
#else
    return false;
#endif
}

const char* platform_name() {
#ifdef __QNXNTO__
    return "QNX";
#elif defined(_WIN32)
    return "Windows";
#elif defined(__linux__)
    return "Linux";
#else
    return "Other";
#endif
}
}
