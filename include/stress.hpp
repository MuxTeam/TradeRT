#pragma once
#include <atomic>
#include <chrono>
#include <cstdint>
#include <thread>
#include <vector>

namespace tradert {

constexpr int max_stress_workers = 16;
constexpr std::int64_t max_stress_duration_ms = 60000;

struct StressConfig {
    int workers = 0;                 // 0..16 (0 = disabled)
    int intensity = 50;              // 1..100 (% duty cycle per 10ms slice)
    std::int64_t duration_ms = 5000; // 1..60000 hard auto-stop bound
    int priority = -1;               // -1 = default; 1..31 on QNX (for controlled FR-36 priority inversion)
};

class CpuStress {
    StressConfig cfg_;
    std::atomic<bool> stop_{false};
    std::atomic<std::uint64_t> iterations_{0};
    std::chrono::steady_clock::time_point start_{};
    std::chrono::steady_clock::time_point end_{};
    std::vector<std::thread> threads_;
    bool active_ = false;
public:
    explicit CpuStress(const StressConfig& cfg);
    ~CpuStress();
    CpuStress(const CpuStress&) = delete;
    CpuStress& operator=(const CpuStress&) = delete;

    void stop();
    bool active() const noexcept { return active_; }
    std::uint64_t iterations() const noexcept { return iterations_.load(std::memory_order_relaxed); }
    std::int64_t elapsed_ms() const noexcept;
    const StressConfig& config() const noexcept { return cfg_; }
};

}
