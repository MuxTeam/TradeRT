#include "transport.hpp"
#include <iostream>
#include <stdexcept>
using namespace tradert;

void check(bool b, const char* msg) {
    if (!b) throw std::runtime_error(msg);
}

void suite(bool native) {
    auto e = make_transport(native);
    Order o{1, 1, 10000, 10002, 5, 1};

    // Valid BUY fills up to +20 position limit
    for (int i = 0; i < 4; ++i) {
        auto r = e->submit(o);
        check(r.reason == Reason::Filled && r.fill_price == 10002 && r.position == (i + 1) * 5, "buy fill");
    }

    // Positive position limit reject must not mutate position
    auto r = e->submit(o);
    check(r.reason == Reason::Position && r.fill_price == 0 && r.position == 20, "pos limit +20");

    // Quantity limit reject
    o.qty = 50;
    r = e->submit(o);
    check(r.reason == Reason::Quantity && r.fill_price == 0 && r.position == 20, "qty limit");

    // Spread limit reject
    o.qty = 5;
    o.ask = 10020;
    r = e->submit(o);
    check(r.reason == Reason::Spread && r.fill_price == 0 && r.position == 20, "spread limit");

    // Valid SELL fill at bid
    o.ask = 10002;
    o.side = -1;
    r = e->submit(o);
    check(r.reason == Reason::Filled && r.position == 15 && r.fill_price == 10000, "sell fill");

    // Invalid parameter checks (including negative id to verify IPC shutdown safety)
    o.qty = 0;
    r = e->submit(o);
    check(r.reason == Reason::Invalid && r.fill_price == 0 && r.position == 15, "invalid qty=0");

    o.qty = 5; o.id = 0;
    r = e->submit(o);
    check(r.reason == Reason::Invalid && r.fill_price == 0 && r.position == 15, "invalid id=0");

    o.id = -1;
    r = e->submit(o);
    check(r.reason == Reason::Invalid && r.fill_price == 0 && r.position == 15, "invalid id=-1");

    o.id = 1; o.ts_ms = -1;
    r = e->submit(o);
    check(r.reason == Reason::Invalid && r.fill_price == 0 && r.position == 15, "invalid ts_ms<0");

    o.ts_ms = 1; o.side = 0;
    r = e->submit(o);
    check(r.reason == Reason::Invalid && r.fill_price == 0 && r.position == 15, "invalid side=0");

    o.side = 1; o.bid = 10005; o.ask = 10002;
    r = e->submit(o);
    check(r.reason == Reason::Invalid && r.fill_price == 0 && r.position == 15, "invalid crossed");

    o.bid = 10000; o.ask = max_price + 1;
    r = e->submit(o);
    check(r.reason == Reason::Invalid && r.fill_price == 0 && r.position == 15, "invalid max_price");

    o.ask = 10002; o.qty = max_quantity + 1;
    r = e->submit(o);
    check(r.reason == Reason::Invalid && r.fill_price == 0 && r.position == 15, "invalid max_quantity");

    // Rejection priority: Spread > Quantity > Notional > Position
    Order prio{1, 1, 999999, 1000015, 50, 1}; // violates spread, qty, notional, position
    r = e->submit(prio);
    check(r.reason == Reason::Spread && r.fill_price == 0 && r.position == 15, "priority spread");

    prio.ask = 1000000; // violates qty, notional, position
    r = e->submit(prio);
    check(r.reason == Reason::Quantity && r.fill_price == 0 && r.position == 15, "priority qty");

    prio.qty = 5; // violates notional (5,000,000 > 2,000,000) and position (15+5=20 ok, make 6)
    prio.qty = 6;
    r = e->submit(prio);
    check(r.reason == Reason::Notional && r.fill_price == 0 && r.position == 15, "priority notional");

    // Negative position limit (-20)
    o = Order{1, 1, 10000, 10002, 10, -1};
    for (int i = 0; i < 3; ++i) {
        r = e->submit(o);
        check(r.reason == Reason::Filled && r.fill_price == 10000, "sell down");
    }
    check(r.position == -15, "pos -15");
    r = e->submit(o);
    check(r.reason == Reason::Position && r.fill_price == 0 && r.position == -15, "pos limit -20");

    // Exact boundary tests on a fresh transport: spread==10, qty==10, notional==2,000,000
    auto b = make_transport(native);
    r = b->submit(Order{1, 0, 199990, 200000, 10, 1}); // spread=10, qty=10, notional=2,000,000
    check(r.reason == Reason::Filled && r.fill_price == 200000 && r.position == 10, "exact boundary fill");
    r = b->submit(Order{2, 1, 199990, 200001, 10, 1}); // spread=11
    check(r.reason == Reason::Spread && r.fill_price == 0 && r.position == 10, "boundary spread 11");
    r = b->submit(Order{3, 2, 199991, 200001, 10, 1}); // spread=10, notional=2,000,010
    check(r.reason == Reason::Notional && r.fill_price == 0 && r.position == 10, "boundary notional +10");
    r = b->submit(Order{4, 3, max_price - 5, max_price, 10, 1}); // max_price * 10 = 10^10, no int64 overflow
    check(r.reason == Reason::Notional && r.fill_price == 0 && r.position == 10, "max_price no overflow");
}

int main() {
    try {
        suite(false);
        if (native_available()) suite(true);
        std::cout << "Risk tests PASS\n";
        return 0;
    } catch (const std::exception& e) {
        std::cerr << e.what() << '\n';
        return 1;
    }
}
