#include "engine.hpp"
#include <stdexcept>

namespace tradert {

Engine::Engine(Limits l, size_t dedup_window) : limits_(l), dedup_window_(dedup_window) {
    if (dedup_window_ > 1000000) throw std::runtime_error("Dedup window exceeds bound (1,000,000)");
    if (dedup_window_ > 0) {
        dedup_ring_.assign(dedup_window_, 0);
        dedup_set_.reserve(dedup_window_);
    }
}

void Engine::restore_position(std::int64_t pos) {
    if (pos > limits_.max_position || pos < -limits_.max_position)
        throw std::runtime_error("Restored position exceeds limits");
    position_ = pos;
}

void Engine::seed_committed_id(std::int64_t order_id) {
    if (dedup_window_ == 0 || order_id <= 0) return;
    if (dedup_set_.count(order_id) > 0) return;
    std::int64_t old = dedup_ring_[dedup_cursor_];
    if (old > 0) dedup_set_.erase(old);
    dedup_ring_[dedup_cursor_] = order_id;
    dedup_set_.insert(order_id);
    dedup_cursor_ = (dedup_cursor_ + 1) % dedup_window_;
}

Result Engine::process(const Order& o) {
    auto reject = [&](Reason r) { return Result{r, 0, position_}; };
    if (o.id <= 0 || o.ts_ms < 0 || (o.side != 1 && o.side != -1) ||
        o.qty <= 0 || o.qty > max_quantity || o.bid <= 0 || o.ask < o.bid || o.ask > max_price)
        return reject(Reason::Invalid);
    if (dedup_window_ > 0 && dedup_set_.count(o.id) > 0)
        return reject(Reason::Duplicate);
    if (kill_switch_active_) return reject(Reason::KillSwitch);
    if (o.ask - o.bid > limits_.max_spread) return reject(Reason::Spread);
    if (o.qty > limits_.max_order) return reject(Reason::Quantity);
    auto price = o.side == 1 ? o.ask : o.bid;
    if (o.qty * price > limits_.max_notional) return reject(Reason::Notional);
    auto next = position_ + o.side * o.qty;
    if (next > limits_.max_position || next < -limits_.max_position) return reject(Reason::Position);
    position_ = next;
    if (dedup_window_ > 0) seed_committed_id(o.id);
    return {Reason::Filled, price, position_};
}

const char* reason_name(Reason r) {
    switch (r) {
        case Reason::Filled: return "FILLED";
        case Reason::Invalid: return "INVALID";
        case Reason::Spread: return "SPREAD";
        case Reason::Quantity: return "QUANTITY";
        case Reason::Notional: return "NOTIONAL";
        case Reason::Position: return "POSITION";
        case Reason::KillSwitch: return "KILL_SWITCH";
        case Reason::Duplicate: return "DUPLICATE";
    }
    return "UNKNOWN";
}

Limits limits_for_profile(const std::string& profile_name) {
    if (profile_name == "default") return Limits{10, 20, 10, 2000000};
    if (profile_name == "nasdaq") return Limits{10, 20, 200, 13200000};
    if (profile_name == "nasdaq-tight") return Limits{5, 10, 160, 13170000};
    if (profile_name == "nasdaq-stress") return Limits{10, 20, 250, 26500000};
    throw std::runtime_error("Unknown risk profile: " + profile_name);
}
}
