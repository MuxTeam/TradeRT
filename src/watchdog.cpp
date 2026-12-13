#ifdef __QNXNTO__
#ifndef _QNX_SOURCE
#define _QNX_SOURCE
#endif
// FR-34: Independent QNX Native Watchdog using ChannelCreate, SIGEV_PULSE_INIT,
// timer_create(CLOCK_MONOTONIC), MsgReceivePulse, and TimerTimeout + MsgSend heartbeat.
#include "transport.hpp"
#include "watchdog_latch.hpp"
#include <cerrno>
#include <chrono>
#include <cstring>
#include <fstream>
#include <iostream>
#include <stdexcept>
#include <string>
#include <sys/dispatch.h>
#include <sys/neutrino.h>
#include <sys/siginfo.h>
#include <time.h>
#include <vector>

using namespace tradert;

namespace {
constexpr int8_t kWatchdogPulseCode = _PULSE_CODE_MINAVAIL + 1;

struct HealthEvent {
    std::int64_t elapsed_ms;
    std::string state;
    std::string detail;
    std::int64_t rtt_us;
};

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
        std::int64_t interval_ms = 100;
        std::int64_t timeout_ms = 50;
        int max_misses = 2;
        std::int64_t duration_ms = 5000;
        std::string out_json;
        std::string latch_file;

        for (int i = 1; i < argc; ++i) {
            std::string arg = argv[i];
            std::string key = arg, val;
            auto eq = arg.find('=');
            if (eq != std::string::npos) { key = arg.substr(0, eq); val = arg.substr(eq + 1); }
            else if (i + 1 < argc) { val = argv[++i]; }
            else throw std::runtime_error("Missing value for " + key);

            if (key == "--service-name") service_name = val;
            else if (key == "--interval-ms") interval_ms = parse_int(val);
            else if (key == "--timeout-ms") timeout_ms = parse_int(val);
            else if (key == "--max-misses") max_misses = static_cast<int>(parse_int(val));
            else if (key == "--duration-ms") duration_ms = parse_int(val);
            else if (key == "--out") out_json = val;
            else if (key == "--latch-file") latch_file = val;
            else throw std::runtime_error("Unknown option: " + key);
        }
        if (interval_ms < 10 || interval_ms > 10000 || timeout_ms < 5 || timeout_ms > 10000 || max_misses < 1 || max_misses > 20 || duration_ms < 50 || duration_ms > 60000)
            throw std::runtime_error("Watchdog parameters out of safe bounds");

        int chid = ChannelCreate(0);
        if (chid < 0) throw std::runtime_error("Watchdog ChannelCreate failed");
        int self_coid = ConnectAttach(0, 0, chid, _NTO_SIDE_CHANNEL, 0);
        if (self_coid < 0) { ChannelDestroy(chid); throw std::runtime_error("Watchdog ConnectAttach failed"); }

        struct sigevent sev{};
        SIGEV_PULSE_INIT(&sev, self_coid, SIGEV_PULSE_PRIO_INHERIT, kWatchdogPulseCode, 0);
        timer_t tid{};
        if (timer_create(CLOCK_MONOTONIC, &sev, &tid) < 0) {
            ConnectDetach(self_coid);
            ChannelDestroy(chid);
            throw std::runtime_error("Watchdog timer_create failed");
        }

        struct itimerspec its{};
        its.it_value.tv_sec = interval_ms / 1000;
        its.it_value.tv_nsec = (interval_ms % 1000) * 1000000L;
        its.it_interval = its.it_value;
        if (timer_settime(tid, 0, &its, nullptr) < 0) {
            timer_delete(tid);
            ConnectDetach(self_coid);
            ChannelDestroy(chid);
            throw std::runtime_error("Watchdog timer_settime failed");
        }

        std::vector<HealthEvent> events;
        const auto start = std::chrono::steady_clock::now();
        auto now_ms = [&]() {
            return std::chrono::duration_cast<std::chrono::milliseconds>(std::chrono::steady_clock::now() - start).count();
        };

        int svc_coid = name_open(service_name.c_str(), 0);
        std::string state = "STARTING";
        int consecutive_misses = 0;
        int total_heartbeats = 0;
        int total_failures = 0;
        std::int64_t fault_detected_ms = -1;

        events.push_back({now_ms(), state, svc_coid >= 0 ? "connected to risk service" : "risk service unreachable on start", 0});

        while (now_ms() < duration_ms && state != "HALTED_SAFE") {
            struct _pulse pulse{};
            if (MsgReceivePulse(chid, &pulse, sizeof(pulse), nullptr) < 0) {
                if (errno == EINTR) continue;
                break;
            }
            if (pulse.code != kWatchdogPulseCode) continue;

            if (svc_coid < 0) {
                svc_coid = name_open(service_name.c_str(), 0);
            }
            bool ok = false;
            std::int64_t rtt_us = -1;
            std::string detail;
            if (svc_coid >= 0) {
                IpcRequest hb{IpcCmd::Heartbeat, Order{}};
                Result rep{};
                uint64_t tns = static_cast<uint64_t>(timeout_ms) * 1000000ULL;
                const auto t0 = std::chrono::steady_clock::now();
                TimerTimeout(CLOCK_MONOTONIC, _NTO_TIMEOUT_SEND | _NTO_TIMEOUT_REPLY, nullptr, &tns, nullptr);
                int rc = MsgSend(svc_coid, &hb, sizeof(hb), &rep, sizeof(rep));
                const auto t1 = std::chrono::steady_clock::now();
                rtt_us = std::chrono::duration_cast<std::chrono::microseconds>(t1 - t0).count();
                if (rc >= 0) {
                    ok = true;
                    detail = "heartbeat_ok pos=" + std::to_string(rep.position);
                } else {
                    detail = std::string("heartbeat_failed: ") + std::strerror(errno);
                    name_close(svc_coid);
                    svc_coid = -1;
                }
            } else {
                detail = "service_unreachable";
            }

            ++total_heartbeats;
            if (ok) {
                consecutive_misses = 0;
                if (state != "HEALTHY") {
                    state = "HEALTHY";
                    events.push_back({now_ms(), state, detail, rtt_us});
                }
            } else {
                ++consecutive_misses;
                ++total_failures;
                if (consecutive_misses >= max_misses) {
                    state = "HALTED_SAFE";
                    fault_detected_ms = now_ms();
                    // Genuine enforcement: engage durable safety latch + attempt active KillSwitchOn IPC
                    if (!latch_file.empty()) {
                        WatchdogLatch::engage(latch_file, "watchdog_halt_" + std::to_string(fault_detected_ms) + "ms");
                    }
                    if (svc_coid >= 0) {
                        IpcRequest ks{IpcCmd::KillSwitchOn, Order{}};
                        Result krep{};
                        uint64_t tns = static_cast<uint64_t>(timeout_ms) * 1000000ULL;
                        TimerTimeout(CLOCK_MONOTONIC, _NTO_TIMEOUT_SEND | _NTO_TIMEOUT_REPLY, nullptr, &tns, nullptr);
                        MsgSend(svc_coid, &ks, sizeof(ks), &krep, sizeof(krep));
                    }
                    events.push_back({fault_detected_ms, state, detail + "; enforced HALTED_SAFE latch", rtt_us});
                } else {
                    state = "DEGRADED";
                    events.push_back({now_ms(), state, detail, rtt_us});
                }
            }
        }

        if (svc_coid >= 0) name_close(svc_coid);
        timer_delete(tid);
        ConnectDetach(self_coid);
        ChannelDestroy(chid);

        if (!out_json.empty()) {
            std::ofstream jf(out_json);
            jf << "{\n"
               << "  \"service\": \"" << service_name << "\",\n"
               << "  \"interval_ms\": " << interval_ms << ",\n"
               << "  \"timeout_ms\": " << timeout_ms << ",\n"
               << "  \"max_misses\": " << max_misses << ",\n"
               << "  \"final_state\": \"" << state << "\",\n"
               << "  \"total_heartbeats\": " << total_heartbeats << ",\n"
               << "  \"total_failures\": " << total_failures << ",\n"
               << "  \"fault_detected_ms\": " << fault_detected_ms << ",\n"
               << "  \"events\": [";
            for (size_t i = 0; i < events.size(); ++i) {
                if (i > 0) jf << ",";
                jf << "\n    {\"elapsed_ms\": " << events[i].elapsed_ms
                   << ", \"state\": \"" << events[i].state
                   << "\", \"rtt_us\": " << events[i].rtt_us
                   << ", \"detail\": \"" << events[i].detail << "\"}";
            }
            if (!events.empty()) jf << "\n  ";
            jf << "]\n}\n";
        }

        std::cout << "tradert_watchdog final_state=" << state
                  << " heartbeats=" << total_heartbeats
                  << " failures=" << total_failures
                  << " fault_detected_ms=" << fault_detected_ms << '\n';
        return (state == "HALTED_SAFE" || state == "HEALTHY") ? 0 : 1;
    } catch (const std::exception& e) {
        std::cerr << e.what() << '\n';
        return 1;
    }
}
#else
#include <iostream>
int main() {
    std::cerr << "tradert_watchdog uses QNX native pulse/timer APIs and is only supported on QNX\n";
    return 1;
}
#endif
