#pragma once
#include <cstddef>
#include <cstdint>
#include <string>
#include <unordered_set>
#include <vector>

namespace tradert {
constexpr std::int64_t max_price = 1000000000;
constexpr std::int64_t max_quantity = 1000000;

struct Tick { std::int64_t ts_ms, bid, ask; };
struct Order { std::int64_t id, ts_ms, bid, ask, qty; int side; }; // side +1 buy, -1 sell
struct Limits {
    std::int64_t max_order = 10;
    std::int64_t max_position = 20;
    std::int64_t max_spread = 10;
    std::int64_t max_notional = 2000000;
};

enum class Reason : int { Filled, Invalid, Spread, Quantity, Notional, Position, KillSwitch, Duplicate };
struct Result { Reason reason; std::int64_t fill_price, position; };

class Engine {
    Limits limits_;
    std::int64_t position_ = 0;
    bool kill_switch_active_ = false;
    size_t dedup_window_ = 0;
    size_t dedup_cursor_ = 0;
    std::vector<std::int64_t> dedup_ring_;
    std::unordered_set<std::int64_t> dedup_set_;
public:
    explicit Engine(Limits l = {}, size_t dedup_window = 0);
    Result process(const Order& o);
    void activate_kill_switch() noexcept { kill_switch_active_ = true; }
    void recover_kill_switch() noexcept { kill_switch_active_ = false; }
    bool kill_switch_active() const noexcept { return kill_switch_active_; }
    std::int64_t position() const noexcept { return position_; }
    void restore_position(std::int64_t pos);
    void seed_committed_id(std::int64_t order_id);
};

const char* reason_name(Reason r);
Limits limits_for_profile(const std::string& profile_name);
}
