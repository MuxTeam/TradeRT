#include "transport.hpp"
#include <stdexcept>
#include <type_traits>
#ifdef __QNXNTO__
#include <cerrno>
#include <cstdlib>
#include <sys/neutrino.h>
#include <thread>
#include <unistd.h>
#endif
namespace tradert {
static_assert(std::is_trivially_copyable<Order>::value, "Order must be trivially copyable for QNX MsgSend/MsgReceive");
static_assert(std::is_trivially_copyable<Result>::value, "Result must be trivially copyable for QNX MsgReply");
class Direct final: public Transport {
    Engine engine_;
public:
    explicit Direct(Limits l): engine_(l) {}
    Result submit(const Order& o) override { return engine_.process(o); }
};
#ifdef __QNXNTO__
// Native synchronous IPC; one client, one server thread, same process for MVP.
// Explicit shutdown flag prevents any collision with invalid Order fields (e.g. id == -1).
class Native final: public Transport {
    struct Request { bool shutdown; Order order; };
    int chid_ = -1, coid_ = -1;
    std::thread worker_;
    Engine engine_;
    void serve() {
        for (;;) {
            Request req{};
            int rcvid = MsgReceive(chid_, &req, sizeof(req), nullptr);
            if (rcvid < 0) {
                if (errno == EINTR) continue;
                std::abort();
            }
            if (rcvid == 0) continue; // ignore pulses
            if (req.shutdown) {
                Result stop{Reason::Invalid, 0, 0};
                if (MsgReply(rcvid, 0, &stop, sizeof(stop)) < 0) std::abort();
                return;
            }
            auto result = engine_.process(req.order);
            if (MsgReply(rcvid, 0, &result, sizeof(result)) < 0) std::abort();
        }
    }
public:
    explicit Native(Limits l): engine_(l) {
        chid_ = ChannelCreate(0);
        if (chid_ < 0) throw std::runtime_error("ChannelCreate failed");
        coid_ = ConnectAttach(0, getpid(), chid_, _NTO_SIDE_CHANNEL, 0);
        if (coid_ < 0) {
            ChannelDestroy(chid_);
            chid_ = -1;
            throw std::runtime_error("ConnectAttach failed");
        }
        try {
            worker_ = std::thread([this] { serve(); });
        } catch (...) {
            ConnectDetach(coid_);
            ChannelDestroy(chid_);
            coid_ = -1;
            chid_ = -1;
            throw;
        }
    }
    Result submit(const Order& o) override {
        Request req{false, o};
        Result r{};
        if (MsgSend(coid_, &req, sizeof(req), &r, sizeof(r)) < 0)
            throw std::runtime_error("MsgSend failed");
        return r;
    }
    ~Native() override {
        if (worker_.joinable()) {
            Request stop{true, Order{}};
            Result r{};
            if (MsgSend(coid_, &stop, sizeof(stop), &r, sizeof(r)) < 0) std::abort();
            worker_.join();
        }
        if (coid_ >= 0) ConnectDetach(coid_);
        if (chid_ >= 0) ChannelDestroy(chid_);
    }
};
#endif
std::unique_ptr<Transport> make_transport(bool native, Limits l) {
#ifdef __QNXNTO__
    if (native) return std::make_unique<Native>(l);
#else
    if (native) throw std::runtime_error("Native QNX IPC is not available on this host");
#endif
    return std::make_unique<Direct>(l);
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
