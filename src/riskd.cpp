#ifdef __QNXNTO__
#ifndef _QNX_SOURCE
#define _QNX_SOURCE
#endif
#include "transport.hpp"
#include "watchdog_latch.hpp"
#include <atomic>
#include <cerrno>
#include <chrono>
#include <csignal>
#include <cstring>
#include <iostream>
#include <pthread.h>
#include <sched.h>
#include <stdexcept>
#include <string>
#include <sys/dispatch.h>
#include <sys/neutrino.h>
#include <thread>

using namespace tradert;

namespace {
std::atomic<bool> g_stop{false};
void on_signal(int) { g_stop.store(true, std::memory_order_relaxed); }

std::int64_t parse_int(const std::string& s) {
    size_t n = 0;
    auto x = std::stoll(s, &n);
    if (n != s.size()) throw std::runtime_error("Invalid integer: " + s);
    return x;
}
}

int main(int argc, char** argv) {
    try {
        std::string service_name = "tradert_riskd";
        Limits limits{};
        SchedPolicy sched_pol = SchedPolicy::Default;
        int sched_prio = -1;
        size_t dedup_window = 0;
        std::string latch_file;
        std::int64_t watchdog_timeout_ms = 0;

        for (int i = 1; i < argc; ++i) {
            std::string arg = argv[i];
            std::string key = arg, val;
            auto eq = arg.find('=');
            if (eq != std::string::npos) {
                key = arg.substr(0, eq);
                val = arg.substr(eq + 1);
            } else if (i + 1 < argc) {
                val = argv[++i];
            } else {
                throw std::runtime_error("Missing value for " + key);
            }
            if (key == "--service-name") service_name = val;
            else if (key == "--risk-profile") limits = limits_for_profile(val);
            else if (key == "--max-order") limits.max_order = parse_int(val);
            else if (key == "--max-position") limits.max_position = parse_int(val);
            else if (key == "--max-spread") limits.max_spread = parse_int(val);
            else if (key == "--max-notional") limits.max_notional = parse_int(val);
            else if (key == "--sched-policy") sched_pol = parse_sched_policy(val);
            else if (key == "--sched-priority") sched_prio = static_cast<int>(parse_int(val));
            else if (key == "--dedup-window") dedup_window = static_cast<size_t>(parse_int(val));
            else if (key == "--latch-file") latch_file = val;
            else if (key == "--watchdog-timeout-ms") watchdog_timeout_ms = parse_int(val);
            else throw std::runtime_error("Unknown option: " + key);
        }

        if (sched_pol != SchedPolicy::Default || sched_prio != -1) {
            if (sched_prio < 1 || sched_prio > max_safe_sched_priority)
                throw std::runtime_error("Invalid sched priority (1..31)");
            int target_pol = (sched_pol == SchedPolicy::Fifo) ? SCHED_FIFO : SCHED_RR;
            struct sched_param sp{};
            sp.sched_priority = sched_prio;
            int rc = pthread_setschedparam(pthread_self(), target_pol, &sp);
            if (rc != 0) throw std::runtime_error(std::string("pthread_setschedparam failed: ") + std::strerror(rc));
        }

        std::signal(SIGINT, on_signal);
        std::signal(SIGTERM, on_signal);

        name_attach_t* attach = name_attach(nullptr, service_name.c_str(), 0);
        if (!attach) {
            throw std::runtime_error(std::string("name_attach failed for '") + service_name + "': " + std::strerror(errno));
        }

        Engine engine(limits, dedup_window);
        std::int64_t pending_delay_ms = 0;
        std::int64_t pending_hang_ms = 0;
        auto last_hb = std::chrono::steady_clock::now();
        bool hb_seen = false;
        std::cout << "tradert_riskd READY service=" << service_name
                  << " limits=" << limits.max_order << "/" << limits.max_position
                  << "/" << limits.max_spread << "/" << limits.max_notional << std::endl;

        union RecvBuf { struct _pulse pulse; IpcRequest req; };
        while (!g_stop.load(std::memory_order_relaxed)) {
            RecvBuf buf{};
            int rcvid = MsgReceive(attach->chid, &buf, sizeof(buf), nullptr);
            if (rcvid < 0) {
                if (errno == EINTR) continue;
                break;
            }
            if (rcvid == 0) {
                if (buf.pulse.code == _PULSE_CODE_UNBLOCK) {
                    MsgError(buf.pulse.value.sival_int, ETIMEDOUT);
                }
                continue;
            }
            const auto& req = buf.req;
            if (req.cmd == IpcCmd::Shutdown) {
                Result stop{Reason::Invalid, 0, engine.position()};
                MsgReply(rcvid, 0, &stop, sizeof(stop));
                break;
            }
            if (req.cmd == IpcCmd::Heartbeat) {
                last_hb = std::chrono::steady_clock::now();
                hb_seen = true;
                if (pending_hang_ms > 0) {
                    auto h = pending_hang_ms;
                    pending_hang_ms = 0;
                    std::this_thread::sleep_for(std::chrono::milliseconds(h));
                }
                Result hb{engine.kill_switch_active() ? Reason::KillSwitch : Reason::Filled, 0, engine.position()};
                MsgReply(rcvid, 0, &hb, sizeof(hb));
                continue;
            }
            if (req.cmd == IpcCmd::InjectDelay) {
                pending_delay_ms = req.order.ts_ms;
                Result ack{Reason::Filled, 0, engine.position()};
                MsgReply(rcvid, 0, &ack, sizeof(ack));
                continue;
            }
            if (req.cmd == IpcCmd::InjectHang) {
                pending_hang_ms = req.order.ts_ms;
                Result ack{Reason::Filled, 0, engine.position()};
                MsgReply(rcvid, 0, &ack, sizeof(ack));
                continue;
            }
            if (req.cmd == IpcCmd::KillSwitchOn) {
                engine.activate_kill_switch();
                Result ack{Reason::KillSwitch, 0, engine.position()};
                MsgReply(rcvid, 0, &ack, sizeof(ack));
                continue;
            }
            if (req.cmd == IpcCmd::KillSwitchOff) {
                engine.recover_kill_switch();
                Result ack{Reason::Filled, 0, engine.position()};
                MsgReply(rcvid, 0, &ack, sizeof(ack));
                continue;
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
            // Enforce watchdog latch and self-halt if watchdog heartbeats ceased
            if (WatchdogLatch::is_halted(latch_file)) {
                engine.activate_kill_switch();
            } else if (watchdog_timeout_ms > 0 && hb_seen) {
                auto elapsed = std::chrono::duration_cast<std::chrono::milliseconds>(
                    std::chrono::steady_clock::now() - last_hb).count();
                if (elapsed > watchdog_timeout_ms) {
                    engine.activate_kill_switch();
                    if (!latch_file.empty()) WatchdogLatch::engage(latch_file, "watchdog_heartbeat_lost");
                }
            }
            auto result = engine.process(req.order);
            MsgReply(rcvid, 0, &result, sizeof(result));
        }

        name_detach(attach, 0);
        std::cout << "tradert_riskd STOPPED final_position=" << engine.position() << std::endl;
        return 0;
    } catch (const std::exception& e) {
        std::cerr << e.what() << '\n';
        return 1;
    }
}
#else
#include <iostream>
int main() {
    std::cerr << "tradert_riskd is only supported on QNX\n";
    return 1;
}
#endif
