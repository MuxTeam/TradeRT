#pragma once
// FR-40: Minimal reusable domain-neutral workload specification interface.
#include <cstdint>
#include <string>

namespace tradert {

struct WorkloadSpec {
    std::string name = "generic-ipc";
    std::int64_t events = 1000;
    std::int64_t rate_hz = 10000;
    std::int64_t burst_size = 100;
    std::int64_t budget_us = 1000;
    std::uint64_t seed = 42;
    std::int64_t fault_at_event = -1;
    std::int64_t fault_delay_ms = 0;
};

}
