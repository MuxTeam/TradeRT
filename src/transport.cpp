#include "transport.hpp"
#include <stdexcept>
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
#include <thread>
#include <unistd.h>
#endif

namespace tradert {
static_assert(std::is_trivially_copyable<Order>::value, "Order must be trivially copyable for QNX MsgSend/MsgReceive");
static_assert(std::is_trivially_copyable<Result>::value, "Result must be trivially copyable for QNX MsgReply");
static_assert(std::is_trivially_copyable<IpcRequest>::value, "IpcRequest must be trivially copyable for QNX MsgSend/MsgReceive");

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
public:
    explicit Direct(Limits l, const SchedConfig& sc) : engine_(l) {
        validate_sched_config(sc);
        if (sc.policy != SchedPolicy::Default || sc.priority != -1) {
            throw std::runtime_error("QNX priority scheduling is only supported in native QNX mode");
        }
        report_.scope = sched_scope_name(sc.scope);
        report_.note = "direct mode uses default OS thread scheduling";
    }
    Result submit(const Order& o) override { return engine_.process(o); }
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

// Native synchronous IPC; one client, one server thread, same process.
class Native final : public Transport {
    int chid_ = -1, coid_ = -1;
    std::thread worker_;
    Engine engine_;
    SchedReport report_;
    bool restore_client_ = false;
    int orig_client_pol_ = 0;
    struct sched_param orig_client_param_{};

    void serve(const SchedConfig& sc, std::promise<SchedReport> init_promise) {
        try {
            SchedReport rep;
            rep.requested_policy = sched_policy_name(sc.policy);
            rep.requested_priority = sc.priority;
            rep.scope = sched_scope_name(sc.scope);
            const bool apply_srv = (sc.scope == SchedScope::Server || sc.scope == SchedScope::Both);
            apply_thread_sched(sc, apply_srv, rep.effective_policy, rep.effective_priority, rep.applied);
            rep.note = rep.applied ? "verified QNX server thread scheduling applied" : "default QNX server thread scheduling";
            init_promise.set_value(rep);
        } catch (...) {
            init_promise.set_exception(std::current_exception());
            return;
        }

        for (;;) {
            IpcRequest req{};
            int rcvid = MsgReceive(chid_, &req, sizeof(req), nullptr);
            if (rcvid < 0) {
                if (errno == EINTR) continue;
                std::abort();
            }
            if (rcvid == 0) continue; // ignore pulses
            if (req.cmd == IpcCmd::Shutdown) {
                Result stop{Reason::Invalid, 0, engine_.position()};
                if (MsgReply(rcvid, 0, &stop, sizeof(stop)) < 0) std::abort();
                return;
            }
            if (req.cmd == IpcCmd::KillSwitchOn) {
                engine_.activate_kill_switch();
                Result ack{Reason::KillSwitch, 0, engine_.position()};
                if (MsgReply(rcvid, 0, &ack, sizeof(ack)) < 0) std::abort();
                continue;
            }
            if (req.cmd == IpcCmd::KillSwitchOff) {
                engine_.recover_kill_switch();
                Result ack{Reason::Filled, 0, engine_.position()};
                if (MsgReply(rcvid, 0, &ack, sizeof(ack)) < 0) std::abort();
                continue;
            }
            auto result = engine_.process(req.order);
            if (MsgReply(rcvid, 0, &result, sizeof(result)) < 0) std::abort();
        }
    }
public:
    explicit Native(Limits l, const SchedConfig& sc) : engine_(l) {
        validate_sched_config(sc);
        chid_ = ChannelCreate(0);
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
    Result submit(const Order& o) override {
        IpcRequest req{IpcCmd::Order, o};
        Result r{};
        if (MsgSend(coid_, &req, sizeof(req), &r, sizeof(r)) < 0)
            throw std::runtime_error("MsgSend failed");
        return r;
    }
    void set_kill_switch(bool active) override {
        IpcRequest req{active ? IpcCmd::KillSwitchOn : IpcCmd::KillSwitchOff, Order{}};
        Result r{};
        if (MsgSend(coid_, &req, sizeof(req), &r, sizeof(r)) < 0)
            throw std::runtime_error("MsgSend kill_switch failed");
    }
    SchedReport sched_report() const override { return report_; }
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

// FR-29: Separate-process QNX risk service client using name_open + MsgSend; strict fail-closed semantics.
class NativeProc final : public Transport {
    int coid_ = -1;
    bool failed_closed_ = false;
    SchedReport report_;
    bool restore_client_ = false;
    int orig_client_pol_ = 0;
    struct sched_param orig_client_param_{};
public:
    NativeProc(const std::string& service_name, const SchedConfig& sc) {
        validate_sched_config(sc);
        coid_ = name_open(service_name.c_str(), 0);
        if (coid_ < 0) {
            throw std::runtime_error("Fail-closed: cannot connect to QNX risk service '" + service_name + "': " + std::strerror(errno));
        }
        report_.requested_policy = sched_policy_name(sc.policy);
        report_.requested_priority = sc.priority;
        report_.scope = sched_scope_name(sc.scope);
        report_.effective_policy = "external_process";
        report_.effective_priority = -1;
        report_.applied = false;
        const bool apply_cli = (sc.scope == SchedScope::Client || sc.scope == SchedScope::Both);
        apply_thread_sched(sc, apply_cli,
                           report_.client_effective_policy, report_.client_effective_priority, report_.client_applied,
                           &orig_client_pol_, &orig_client_param_);
        restore_client_ = report_.client_applied;
        report_.note = "separate-process QNX risk service (" + service_name + "); fail-closed on IPC error";
    }
    Result submit(const Order& o) override {
        if (failed_closed_) throw std::runtime_error("Risk service failed closed; refusing new orders");
        IpcRequest req{IpcCmd::Order, o};
        Result r{};
        if (MsgSend(coid_, &req, sizeof(req), &r, sizeof(r)) < 0) {
            failed_closed_ = true;
            throw std::runtime_error(std::string("Risk service unavailable (fail-closed): ") + std::strerror(errno));
        }
        return r;
    }
    void set_kill_switch(bool active) override {
        if (failed_closed_) throw std::runtime_error("Risk service failed closed");
        IpcRequest req{active ? IpcCmd::KillSwitchOn : IpcCmd::KillSwitchOff, Order{}};
        Result r{};
        if (MsgSend(coid_, &req, sizeof(req), &r, sizeof(r)) < 0) {
            failed_closed_ = true;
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
