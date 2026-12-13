// FR-40 & FR-48: Domain-neutral IPC latency & BlackBox Incident Recorder demo (non-financial reuse).
#include "blackbox.hpp"
#include "stress.hpp"
#include "transport.hpp"
#include "workload.hpp"
#include <algorithm>
#include <chrono>
#include <iostream>
#include <memory>
#include <vector>

using namespace tradert;

int main(int argc, char** argv) {
    try {
        WorkloadSpec spec;
        bool use_native = native_available();
        int stress_workers = 0;
        std::string blackbox_out;
        for (int i = 1; i < argc; ++i) {
            std::string a = argv[i];
            if (a == "--direct") use_native = false;
            else if (a == "--native") use_native = true;
            else if (a == "--events" && i + 1 < argc) spec.events = std::stoll(argv[++i]);
            else if (a == "--budget-us" && i + 1 < argc) spec.budget_us = std::stoll(argv[++i]);
            else if (a == "--stress-workers" && i + 1 < argc) stress_workers = std::stoi(argv[++i]);
            else if (a == "--fault-at" && i + 1 < argc) spec.fault_at_event = std::stoll(argv[++i]);
            else if (a == "--fault-delay-ms" && i + 1 < argc) spec.fault_delay_ms = std::stoll(argv[++i]);
            else if (a == "--blackbox-out" && i + 1 < argc) blackbox_out = argv[++i];
        }
        Limits permissive{max_quantity, max_quantity, max_price, max_price * max_quantity};
        auto tr = make_transport(use_native, permissive);
        CpuStress stress(StressConfig{stress_workers, 50, 10000});
        std::unique_ptr<FlightRecorder> bb;
        if (!blackbox_out.empty()) bb = std::make_unique<FlightRecorder>(512, 64);

        std::vector<std::int64_t> lats;
        lats.reserve(static_cast<size_t>(spec.events));
        size_t misses = 0;
        for (std::int64_t i = 1; i <= spec.events; ++i) {
            if (spec.fault_at_event == i && spec.fault_delay_ms > 0) {
                tr->inject_delay_ms(spec.fault_delay_ms);
                if (bb) bb->record(BlackBoxEventType::FaultInjected, i, 0, spec.fault_delay_ms, -1, 2);
            }
            Order ping{i, i, 100, 100, 1, (i & 1) ? 1 : -1};
            const auto t0 = std::chrono::steady_clock::now();
            auto out = tr->submit_checked(ping);
            const auto t1 = std::chrono::steady_clock::now();
            if (out.outcome != OutcomeClass::ConfirmedExecution)
                throw std::runtime_error("Unexpected ping outcome");
            auto ns = std::chrono::duration_cast<std::chrono::nanoseconds>(t1 - t0).count();
            lats.push_back(ns);
            bool miss = ns > spec.budget_us * 1000;
            if (miss) ++misses;
            if (bb) {
                bb->record(miss ? BlackBoxEventType::LatencyMiss : BlackBoxEventType::RequestDone,
                           i, ns, out.result.position, -1, miss ? 1 : 0);
                if (miss && !bb->triggered()) bb->trigger_incident("GENERIC_IPC_DEADLINE_MISS");
            }
        }
        stress.stop();
        if (bb) bb->export_json(blackbox_out, "ipc_ping_demo", platform_name(), use_native ? "native" : "direct", spec.budget_us);
        std::sort(lats.begin(), lats.end());
        auto p50 = lats[lats.size() / 2] / 1000.0;
        auto p99 = lats[std::min(lats.size() - 1, (lats.size() * 99) / 100)] / 1000.0;
        std::cout << "ipc_ping_demo platform=" << platform_name()
                  << " mode=" << (use_native ? "native" : "direct")
                  << " events=" << spec.events
                  << " p50_us=" << p50 << " p99_us=" << p99
                  << " budget_misses=" << misses << '\n';
        return 0;
    } catch (const std::exception& e) {
        std::cerr << e.what() << '\n';
        return 1;
    }
}
