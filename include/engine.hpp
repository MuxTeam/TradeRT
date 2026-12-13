#pragma once
#include <cstdint>
namespace tradert {
constexpr std::int64_t max_price=1000000000;
constexpr std::int64_t max_quantity=1000000;
struct Tick { std::int64_t ts_ms,bid,ask; };
struct Order { std::int64_t id,ts_ms,bid,ask,qty; int side; }; // side +1 buy, -1 sell
struct Limits { std::int64_t max_order=10,max_position=20,max_spread=10,max_notional=2000000; };
enum class Reason : int { Filled, Invalid, Spread, Quantity, Notional, Position };
struct Result { Reason reason; std::int64_t fill_price,position; };
class Engine {
    Limits limits_; std::int64_t position_=0;
public:
    explicit Engine(Limits l={}):limits_(l){}
    Result process(const Order& o);
};
const char* reason_name(Reason r);
}
