#pragma once
// FR-43 & FR-48: Bounded circular real-time Incident Flight Recorder & reusable integration API.
// Zero dynamic allocation and zero disk I/O on the record() hot path.
//
// THREAD-SAFETY CONTRACT (SUPPORTED USAGE):
// - FlightRecorder is a SINGLE-PRODUCER, UNSYNCHRONIZED recorder designed for zero-lock
//   hot-path invocation (~35 ns/event).
// - All calls to record() and trigger_incident() MUST execute on a single owning producer
//   thread (or under caller-managed external synchronization).
// - snapshot() and export_json() MUST only be invoked AFTER the producer loop has stopped
//   (quiesced) or under external mutual exclusion. Concurrent record() + snapshot() is NOT
//   supported and would constitute a data race.
// - For multi-threaded applications, allocate one FlightRecorder per producer thread and
//   merge exported JSON timelines offline.
#include <chrono>
#include <cstddef>
#include <cstdint>
#include <fstream>
#include <stdexcept>
#include <string>
#include <type_traits>
#include <vector>

namespace tradert {

enum class BlackBoxEventType : std::uint8_t {
    RequestDone = 0,
    LatencyMiss = 1,
    WatchdogEvent = 2,
    FaultInjected = 3,
    TimeoutUnknown = 4,
    KillSwitch = 5,
    Custom = 6
};

inline const char* blackbox_event_name(BlackBoxEventType t) {
    switch (t) {
        case BlackBoxEventType::RequestDone: return "REQUEST_DONE";
        case BlackBoxEventType::LatencyMiss: return "LATENCY_MISS";
        case BlackBoxEventType::WatchdogEvent: return "WATCHDOG_EVENT";
        case BlackBoxEventType::FaultInjected: return "FAULT_INJECTED";
        case BlackBoxEventType::TimeoutUnknown: return "TIMEOUT_UNKNOWN";
        case BlackBoxEventType::KillSwitch: return "KILL_SWITCH";
        case BlackBoxEventType::Custom: return "CUSTOM";
    }
    return "UNKNOWN";
}

struct BlackBoxRecord {
    std::uint64_t seq;
    std::int64_t ts_ns;
    std::int64_t request_id;
    std::int64_t latency_ns;
    std::int64_t value;
    int eff_priority;
    BlackBoxEventType type;
    std::uint8_t flags; // bit 0 = deadline_miss, bit 1 = incident_trigger
};
static_assert(std::is_trivially_copyable<BlackBoxRecord>::value, "BlackBoxRecord must be trivially copyable");

class FlightRecorder {
    size_t capacity_ = 0;
    size_t post_window_ = 0;
    std::vector<BlackBoxRecord> ring_;
    size_t head_ = 0;
    size_t count_ = 0;
    std::uint64_t seq_ = 0;
    std::uint64_t dropped_ = 0;
    bool triggered_ = false;
    bool frozen_ = false;
    size_t post_remaining_ = 0;
    std::uint64_t trigger_seq_ = 0;
    std::string trigger_reason_;
    std::chrono::steady_clock::time_point origin_;

    static std::string esc(const std::string& s) {
        std::string o;
        o.reserve(s.size() + 4);
        for (char c : s) {
            if (c == '"' || c == '\\') { o.push_back('\\'); o.push_back(c); }
            else if (c == '\n') o += "\\n";
            else o.push_back(c);
        }
        return o;
    }

public:
    FlightRecorder(const FlightRecorder&) = delete;
    FlightRecorder& operator=(const FlightRecorder&) = delete;

    explicit FlightRecorder(size_t capacity = 2048, size_t post_window = 256)
        : capacity_(capacity), post_window_(post_window), origin_(std::chrono::steady_clock::now()) {
        if (capacity_ < 8 || capacity_ > 65536)
            throw std::runtime_error("BlackBox capacity out of bounds (8..65536)");
        if (post_window_ > capacity_ / 2)
            throw std::runtime_error("BlackBox post_window must be <= capacity/2");
        ring_.resize(capacity_);
    }

    // Non-blocking O(1) hot-path recorder (zero heap alloc, zero I/O).
    void record(BlackBoxEventType type, std::int64_t request_id, std::int64_t latency_ns,
                std::int64_t value, int eff_priority = -1, std::uint8_t flags = 0) noexcept {
        ++seq_;
        if (frozen_) {
            ++dropped_;
            return;
        }
        const auto ts_ns = std::chrono::duration_cast<std::chrono::nanoseconds>(
            std::chrono::steady_clock::now() - origin_).count();
        ring_[head_] = BlackBoxRecord{seq_, ts_ns, request_id, latency_ns, value, eff_priority, type, flags};
        head_ = (head_ + 1) % capacity_;
        if (count_ < capacity_) {
            ++count_;
        } else {
            ++dropped_;
        }
        if (triggered_) {
            if (post_remaining_ == 0) {
                frozen_ = true;
            } else {
                --post_remaining_;
                if (post_remaining_ == 0) frozen_ = true;
            }
        }
    }

    void trigger_incident(const std::string& reason) {
        if (triggered_) return;
        triggered_ = true;
        trigger_seq_ = seq_;
        trigger_reason_ = reason;
        post_remaining_ = post_window_;
        if (post_window_ == 0) frozen_ = true;
    }

    size_t capacity() const noexcept { return capacity_; }
    size_t stored_count() const noexcept { return count_; }
    std::uint64_t total_recorded() const noexcept { return seq_; }
    std::uint64_t dropped_events() const noexcept { return dropped_; }
    bool triggered() const noexcept { return triggered_; }
    bool frozen() const noexcept { return frozen_; }
    std::uint64_t trigger_seq() const noexcept { return trigger_seq_; }
    const std::string& trigger_reason() const noexcept { return trigger_reason_; }

    std::vector<BlackBoxRecord> snapshot() const {
        std::vector<BlackBoxRecord> out;
        out.reserve(count_);
        size_t start = (count_ == capacity_) ? head_ : 0;
        for (size_t i = 0; i < count_; ++i) {
            out.push_back(ring_[(start + i) % capacity_]);
        }
        return out;
    }

    void export_json(const std::string& path, const std::string& app_name,
                     const std::string& platform, const std::string& mode,
                     std::int64_t budget_us) const {
        auto snap = snapshot();
        std::ofstream f(path);
        if (!f) throw std::runtime_error("Cannot write BlackBox JSON: " + path);
        f << "{\n"
          << "  \"schema_version\": \"1.0\",\n"
          << "  \"application\": \"" << esc(app_name) << "\",\n"
          << "  \"platform\": \"" << esc(platform) << "\",\n"
          << "  \"mode\": \"" << esc(mode) << "\",\n"
          << "  \"clock_domain\": \"std::chrono::steady_clock_relative_ns\",\n"
          << "  \"thread_safety\": \"single_producer_unsynchronized_hot_path\",\n"
          << "  \"budget_us\": " << budget_us << ",\n"
          << "  \"capacity\": " << capacity_ << ",\n"
          << "  \"post_window\": " << post_window_ << ",\n"
          << "  \"total_recorded\": " << seq_ << ",\n"
          << "  \"stored_events\": " << snap.size() << ",\n"
          << "  \"dropped_events\": " << dropped_ << ",\n"
          << "  \"incident_triggered\": " << (triggered_ ? "true" : "false") << ",\n"
          << "  \"frozen\": " << (frozen_ ? "true" : "false") << ",\n"
          << "  \"trigger_seq\": " << trigger_seq_ << ",\n"
          << "  \"trigger_reason\": \"" << esc(trigger_reason_) << "\",\n"
          << "  \"events\": [";
        for (size_t i = 0; i < snap.size(); ++i) {
            const auto& r = snap[i];
            if (i > 0) f << ",";
            f << "\n    {\"seq\": " << r.seq
              << ", \"ts_ns\": " << r.ts_ns
              << ", \"request_id\": " << r.request_id
              << ", \"type\": \"" << blackbox_event_name(r.type) << "\""
              << ", \"latency_ns\": " << r.latency_ns
              << ", \"value\": " << r.value
              << ", \"eff_priority\": " << r.eff_priority
              << ", \"flags\": " << static_cast<int>(r.flags) << "}";
        }
        if (!snap.empty()) f << "\n  ";
        f << "]\n}\n";
        if (!f) throw std::runtime_error("BlackBox JSON write failed: " + path);
    }
};

}
