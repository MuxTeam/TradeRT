#include "transport.hpp"
#include <stdexcept>
#include <type_traits>
#ifdef __QNXNTO__
#include <cerrno>
#include <cstdlib>
#include <cstring>
#include <future>
#include <pthread.h>
#include <process.h>
#include <sched.h>
#include <sys/neutrino.h>
#include <thread>
#include <unistd.h>
#endif

namespace tradert {
static_assert(std::is_trivially_copyable<Order>::value, "Order must be trivially copyable for QNX MsgSend/MsgReceive");
static_assert(std::is_trivially_copyable<Result>::value, "Result must be trivially copyable for QNX MsgReply");

const char* sched_policy_name(SchedPolicy p) {
    switch (p) {
        case SchedPolicy::Default: return "default";
        case SchedPolicy::Fifo: return "fifo";
        case SchedPolicy::Rr: return "rr";
    }
    return "default";
}

SchedPolicy parse_sched_policy(const std::string& s) {
    if (s == "default") return SchedPolicy::Default;
    if (s == "fifo") return SchedPolicy::Fifo;
    if (s == "rr") return SchedPolicy::Rr;
    throw std::runtime_error("Invalid sched policy (expected default|fifo|rr): " + s);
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
        report_.requested_policy = "default";
        report_.requested_priority = -1;
        report_.effective_policy = "default";
        report_.effective_priority = -1;
        report_.applied = false;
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

// Native synchronous IPC; one client, one server thread, same process for MVP/Phase 2.
class Native final : public Transport {
    enum class Cmd : int { Order = 0, KillSwitchOn = 1, KillSwitchOff = 2, Shutdown = 3 };
    struct Request { Cmd cmd; Order order; };
    static_assert(std::is_trivially_copyable<Request>::value, "Request must be trivially copyable for QNX MsgSend/MsgReceive");

    int chid_ = -1, coid_ = -1;
    std::thread worker_;
    Engine engine_;
    SchedReport report_;

    void serve(const SchedConfig& sc, std::promise<SchedReport> init_promise) {
        try {
            SchedReport rep;
            rep.requested_policy = sched_policy_name(sc.policy);
            rep.requested_priority = sc.priority;

            int cur_pol = 0;
            struct sched_param cur_param{};
            if (pthread_getschedparam(pthread_self(), &cur_pol, &cur_param) != 0) {
                throw std::runtime_error(std::string("pthread_getschedparam failed: ") + std::strerror(errno));
            }

            if (sc.policy != SchedPolicy::Default || sc.priority != -1) {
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
                rep.effective_policy = posix_policy_name(eff_pol);
                rep.effective_priority = eff_param.sched_priority;
                if (eff_pol != target_pol || eff_param.sched_priority != target_prio) {
                    throw std::runtime_error("Effective QNX scheduling did not match requested policy/priority");
                }
                rep.applied = true;
                rep.note = "verified QNX server thread scheduling applied";
            } else {
                rep.effective_policy = posix_policy_name(cur_pol);
                rep.effective_priority = cur_param.sched_priority;
                rep.applied = false;
                rep.note = "default QNX server thread scheduling";
            }
            init_promise.set_value(rep);
        } catch (...) {
            init_promise.set_exception(std::current_exception());
            return;
        }

        for (;;) {
            Request req{};
            int rcvid = MsgReceive(chid_, &req, sizeof(req), nullptr);
            if (rcvid < 0) {
                if (errno == EINTR) continue;
                std::abort();
            }
            if (rcvid == 0) continue; // ignore pulses
            if (req.cmd == Cmd::Shutdown) {
                Result stop{Reason::Invalid, 0, engine_.position()};
                if (MsgReply(rcvid, 0, &stop, sizeof(stop)) < 0) std::abort();
                return;
            }
            if (req.cmd == Cmd::KillSwitchOn) {
                engine_.activate_kill_switch();
                Result ack{Reason::KillSwitch, 0, engine_.position()};
                if (MsgReply(rcvid, 0, &ack, sizeof(ack)) < 0) std::abort();
                continue;
            }
            if (req.cmd == Cmd::KillSwitchOff) {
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
        coid_ = ConnectAttach(0, 0, chid_, _NTO_SIDE_CHANNEL, 0); // pid=0 attaches to calling process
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
        } catch (...) {
            if (worker_.joinable()) worker_.join();
            ConnectDetach(coid_);
            ChannelDestroy(chid_);
            coid_ = -1;
            chid_ = -1;
            throw;
        }
    }
    Result submit(const Order& o) override {
        Request req{Cmd::Order, o};
        Result r{};
        if (MsgSend(coid_, &req, sizeof(req), &r, sizeof(r)) < 0)
            throw std::runtime_error("MsgSend failed");
        return r;
    }
    void set_kill_switch(bool active) override {
        Request req{active ? Cmd::KillSwitchOn : Cmd::KillSwitchOff, Order{}};
        Result r{};
        if (MsgSend(coid_, &req, sizeof(req), &r, sizeof(r)) < 0)
            throw std::runtime_error("MsgSend kill_switch failed");
    }
    SchedReport sched_report() const override { return report_; }
    ~Native() override {
        if (worker_.joinable()) {
            Request stop{Cmd::Shutdown, Order{}};
            Result r{};
            if (MsgSend(coid_, &stop, sizeof(stop), &r, sizeof(r)) < 0) std::abort();
            worker_.join();
        }
        if (coid_ >= 0) ConnectDetach(coid_);
        if (chid_ >= 0) ChannelDestroy(chid_);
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
