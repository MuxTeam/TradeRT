#include "stress.hpp"
#include <stdexcept>
#ifdef __QNXNTO__
#include <pthread.h>
#include <sched.h>
#endif

namespace tradert {

CpuStress::CpuStress(const StressConfig& cfg) : cfg_(cfg) {
    if (cfg_.workers < 0 || cfg_.workers > max_stress_workers)
        throw std::runtime_error("Invalid stress workers (allowed 0..16)");
    if (cfg_.intensity < 1 || cfg_.intensity > 100)
        throw std::runtime_error("Invalid stress intensity (allowed 1..100)");
    if (cfg_.duration_ms < 1 || cfg_.duration_ms > max_stress_duration_ms)
        throw std::runtime_error("Invalid stress duration_ms (allowed 1..60000)");
    if (cfg_.priority != -1 && (cfg_.priority < 1 || cfg_.priority > 31))
        throw std::runtime_error("Invalid stress priority (allowed 1..31)");
    if (cfg_.workers == 0) return;

    start_ = std::chrono::steady_clock::now();
    const auto deadline = start_ + std::chrono::milliseconds(cfg_.duration_ms);
    const auto busy_us = std::chrono::microseconds(cfg_.intensity * 100);
    const auto sleep_us = std::chrono::microseconds((100 - cfg_.intensity) * 100);
    active_ = true;

    try {
        threads_.reserve(static_cast<size_t>(cfg_.workers));
        for (int w = 0; w < cfg_.workers; ++w) {
            threads_.emplace_back([this, w, deadline, busy_us, sleep_us]() {
#ifdef __QNXNTO__
                if (cfg_.priority >= 1 && cfg_.priority <= 31) {
                    struct sched_param sp{};
                    sp.sched_priority = cfg_.priority;
                    pthread_setschedparam(pthread_self(), SCHED_RR, &sp);
                }
#endif
                std::uint64_t x = 0x9e3779b97f4a7c15ULL ^ static_cast<std::uint64_t>(w + 1);
                std::uint64_t local_iters = 0;
                while (!stop_.load(std::memory_order_relaxed)) {
                    const auto slice_start = std::chrono::steady_clock::now();
                    if (slice_start >= deadline) break;
                    const auto busy_end = std::min(deadline, slice_start + busy_us);
                    while (std::chrono::steady_clock::now() < busy_end) {
                        if (stop_.load(std::memory_order_relaxed)) break;
                        for (int k = 0; k < 256; ++k) {
                            x ^= x << 13;
                            x ^= x >> 7;
                            x ^= x << 17;
                        }
                        ++local_iters;
                    }
                    if (stop_.load(std::memory_order_relaxed) || std::chrono::steady_clock::now() >= deadline) break;
                    if (sleep_us.count() > 0) {
                        std::this_thread::sleep_for(sleep_us);
                    }
                }
                volatile std::uint64_t sink = x;
                (void)sink;
                iterations_.fetch_add(local_iters, std::memory_order_relaxed);
            });
        }
    } catch (...) {
        stop();
        throw;
    }
}

void CpuStress::stop() {
    if (!active_) return;
    stop_.store(true, std::memory_order_relaxed);
    for (auto& t : threads_) {
        if (t.joinable()) t.join();
    }
    threads_.clear();
    end_ = std::chrono::steady_clock::now();
    active_ = false;
}

CpuStress::~CpuStress() {
    stop();
}

std::int64_t CpuStress::elapsed_ms() const noexcept {
    if (cfg_.workers == 0) return 0;
    const auto ref = active_ ? std::chrono::steady_clock::now() : end_;
    return std::chrono::duration_cast<std::chrono::milliseconds>(ref - start_).count();
}

}
