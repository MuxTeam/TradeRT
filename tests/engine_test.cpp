#ifdef __QNXNTO__
#ifndef _QNX_SOURCE
#define _QNX_SOURCE
#endif
#endif
#include "blackbox.hpp"
#include "journal.hpp"
#include "stress.hpp"
#include "transport.hpp"
#include "watchdog_latch.hpp"
#include <chrono>
#include <cstdio>
#include <fstream>
#include <iostream>
#include <stdexcept>
#include <thread>

using namespace tradert;

void check(bool b, const char* msg) {
    if (!b) throw std::runtime_error(msg);
}

template <typename Fn>
void check_throws(Fn&& fn, const char* msg) {
    bool threw = false;
    try { fn(); } catch (const std::exception&) { threw = true; }
    check(threw, msg);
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

    o.side = 1; o.bid = 0; o.ask = 10002;
    r = e->submit(o);
    check(r.reason == Reason::Invalid && r.fill_price == 0 && r.position == 15, "invalid bid=0");

    o.bid = 10005; o.ask = 10002;
    r = e->submit(o);
    check(r.reason == Reason::Invalid && r.fill_price == 0 && r.position == 15, "invalid crossed");

    o.bid = 10000; o.ask = max_price + 1;
    r = e->submit(o);
    check(r.reason == Reason::Invalid && r.fill_price == 0 && r.position == 15, "invalid max_price");

    o.ask = 10002; o.qty = max_quantity + 1;
    r = e->submit(o);
    check(r.reason == Reason::Invalid && r.fill_price == 0 && r.position == 15, "invalid max_quantity");

    // Rejection priority: Spread > Quantity > Notional > Position
    Order prio{1, 1, 999999, 1000015, 50, 1};
    r = e->submit(prio);
    check(r.reason == Reason::Spread && r.fill_price == 0 && r.position == 15, "priority spread");

    prio.ask = 1000000;
    r = e->submit(prio);
    check(r.reason == Reason::Quantity && r.fill_price == 0 && r.position == 15, "priority qty");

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

    // Exact boundary tests on a fresh transport
    auto b = make_transport(native);
    r = b->submit(Order{1, 0, 199990, 200000, 10, 1});
    check(r.reason == Reason::Filled && r.fill_price == 200000 && r.position == 10, "exact boundary fill");
    r = b->submit(Order{2, 1, 199990, 200001, 10, 1});
    check(r.reason == Reason::Spread && r.fill_price == 0 && r.position == 10, "boundary spread 11");
    r = b->submit(Order{3, 2, 199991, 200001, 10, 1});
    check(r.reason == Reason::Notional && r.fill_price == 0 && r.position == 10, "boundary notional +10");
    r = b->submit(Order{4, 3, max_price - 5, max_price, 10, 1});
    check(r.reason == Reason::Notional && r.fill_price == 0 && r.position == 10, "max_price no overflow");

    // Instrument-specific custom limits (NASDAQ US100.cash, scale=100)
    auto nq = make_transport(native, limits_for_profile("nasdaq"));
    r = nq->submit(Order{1, 0, 2631714, 2631859, 5, 1});
    check(r.reason == Reason::Filled && r.fill_price == 2631859 && r.position == 5, "nasdaq buy fill");
    r = nq->submit(Order{2, 10, 2639800, 2640000, 5, 1});
    check(r.reason == Reason::Filled && r.fill_price == 2640000 && r.position == 10, "nasdaq boundary fill");
    r = nq->submit(Order{3, 20, 2631700, 2631901, 5, 1});
    check(r.reason == Reason::Spread && r.fill_price == 0 && r.position == 10, "nasdaq spread reject");
    r = nq->submit(Order{4, 30, 2639856, 2640001, 5, 1});
    check(r.reason == Reason::Notional && r.fill_price == 0 && r.position == 10, "nasdaq notional reject");
    r = nq->submit(Order{5, 40, 2631714, 2631859, 50, 1});
    check(r.reason == Reason::Quantity && r.fill_price == 0 && r.position == 10, "nasdaq qty reject");
    r = nq->submit(Order{6, 50, 2631714, 2631859, 5, -1});
    check(r.reason == Reason::Filled && r.fill_price == 2631714 && r.position == 5, "nasdaq sell fill");
    for (int i = 0; i < 3; ++i) {
        r = nq->submit(Order{7 + i, 60 + i, 2631714, 2631859, 5, 1});
        check(r.reason == Reason::Filled && r.position == 10 + i * 5, "nasdaq climb to +20");
    }
    r = nq->submit(Order{10, 70, 2631714, 2631859, 5, 1});
    check(r.reason == Reason::Position && r.fill_price == 0 && r.position == 20, "nasdaq pos limit +20");

    // FR-19 & FR-20: Emergency Kill Switch activation, priority, position integrity, and controlled recovery
    auto ks = make_transport(native);
    r = ks->submit(Order{1, 0, 10000, 10002, 5, 1});
    check(r.reason == Reason::Filled && r.position == 5, "ks pre-fill");
    ks->set_kill_switch(true);
    // Valid buy & sell orders must reject with KILL_SWITCH without mutating position
    r = ks->submit(Order{2, 1, 10000, 10002, 5, 1});
    check(r.reason == Reason::KillSwitch && r.fill_price == 0 && r.position == 5, "ks blocks buy");
    r = ks->submit(Order{3, 2, 10000, 10002, 5, -1});
    check(r.reason == Reason::KillSwitch && r.fill_price == 0 && r.position == 5, "ks blocks sell");
    // Priority: INVALID still precedes KILL_SWITCH; KILL_SWITCH precedes SPREAD/QUANTITY/NOTIONAL/POSITION
    r = ks->submit(Order{4, 3, 10005, 10002, 5, 1}); // crossed -> INVALID
    check(r.reason == Reason::Invalid && r.fill_price == 0 && r.position == 5, "invalid beats ks");
    r = ks->submit(Order{5, 4, 10000, 10050, 50, 1}); // valid fields, wide spread + oversize qty -> KILL_SWITCH
    check(r.reason == Reason::KillSwitch && r.fill_price == 0 && r.position == 5, "ks beats spread/qty");
    // Explicit recovery restores normal fills
    ks->set_kill_switch(false);
    r = ks->submit(Order{6, 5, 10000, 10002, 5, -1});
    check(r.reason == Reason::Filled && r.fill_price == 10000 && r.position == 0, "ks recovery fill");

    // Max-bound overflow safety: max_quantity * max_price = 10^15 fits in int64_t
    Limits huge{max_quantity, max_quantity, max_price, max_price * max_quantity};
    auto h = make_transport(native, huge);
    r = h->submit(Order{1, 0, max_price, max_price, max_quantity, 1});
    check(r.reason == Reason::Filled && r.fill_price == max_price && r.position == max_quantity, "max bound fill");
}

void test_profiles_stress_and_sched() {
    // FR-21: Named profiles
    auto d = limits_for_profile("default");
    check(d.max_spread == 10 && d.max_notional == 2000000, "default profile");
    auto n = limits_for_profile("nasdaq");
    check(n.max_spread == 200 && n.max_notional == 13200000, "nasdaq profile");
    auto nt = limits_for_profile("nasdaq-tight");
    check(nt.max_order == 5 && nt.max_position == 10, "nasdaq-tight profile");
    auto ns = limits_for_profile("nasdaq-stress");
    check(ns.max_spread == 250 && ns.max_notional == 26500000, "nasdaq-stress profile");
    check_throws([] { (void)limits_for_profile("bogus"); }, "unknown profile throws");

    // FR-15: Bounded CPU stress generator lifecycle & validation
    {
        CpuStress off(StressConfig{0, 50, 100});
        check(!off.active() && off.iterations() == 0, "stress 0 workers");
    }
    {
        CpuStress s(StressConfig{2, 50, 120});
        check(s.active(), "stress active");
        std::this_thread::sleep_for(std::chrono::milliseconds(40));
        s.stop();
        check(!s.active() && s.iterations() > 0 && s.elapsed_ms() >= 20, "stress clean stop");
    }
    check_throws([] { CpuStress s(StressConfig{-1, 50, 100}); }, "stress negative workers");
    check_throws([] { CpuStress s(StressConfig{17, 50, 100}); }, "stress >16 workers");
    check_throws([] { CpuStress s(StressConfig{1, 0, 100}); }, "stress intensity 0");
    check_throws([] { CpuStress s(StressConfig{1, 101, 100}); }, "stress intensity 101");
    check_throws([] { CpuStress s(StressConfig{1, 50, 0}); }, "stress duration 0");
    check_throws([] { CpuStress s(StressConfig{1, 50, 60001}); }, "stress duration >60000");

    // FR-16: Scheduling validation & QNX native scheduling verification
    check_throws([] { (void)make_transport(false, Limits{}, SchedConfig{SchedPolicy::Fifo, 15}); }, "direct rejects sched");
    check_throws([] { (void)parse_sched_policy("bogus"); }, "bad sched policy");
    check_throws([] { (void)parse_sched_scope("bogus"); }, "bad sched scope");
    check(parse_sched_scope("server") == SchedScope::Server && parse_sched_scope("client") == SchedScope::Client && parse_sched_scope("both") == SchedScope::Both, "sched scope parse");
    // FR-29: Missing/unavailable separate-process service must fail closed
    check_throws([] { (void)make_proc_transport("tradert_nonexistent_svc"); }, "proc transport fails closed");
    if (native_available()) {
        check_throws([] { (void)make_transport(true, Limits{}, SchedConfig{SchedPolicy::Fifo, 0}); }, "sched prio 0");
        check_throws([] { (void)make_transport(true, Limits{}, SchedConfig{SchedPolicy::Fifo, 32}); }, "sched prio >31");
        check_throws([] { (void)make_transport(true, Limits{}, SchedConfig{SchedPolicy::Fifo, -1}); }, "sched fifo missing prio");
        auto def_t = make_transport(true);
        auto def_rep = def_t->sched_report();
        check(def_rep.effective_priority > 0 && def_rep.client_effective_priority > 0, "qnx default effective prios");
        {
            auto elev_srv = make_transport(true, Limits{}, SchedConfig{SchedPolicy::Rr, 15, SchedScope::Server});
            auto rep_srv = elev_srv->sched_report();
            check(rep_srv.applied && rep_srv.effective_policy == "rr" && rep_srv.effective_priority == 15 && !rep_srv.client_applied, "qnx server-only rr:15");
        }
        {
            auto elev_cli = make_transport(true, Limits{}, SchedConfig{SchedPolicy::Rr, 15, SchedScope::Client});
            auto rep_cli = elev_cli->sched_report();
            check(!rep_cli.applied && rep_cli.client_applied && rep_cli.client_effective_priority == 15, "qnx client-only rr:15");
        }
        {
            auto elev_both = make_transport(true, Limits{}, SchedConfig{SchedPolicy::Rr, 15, SchedScope::Both});
            auto rep_both = elev_both->sched_report();
            check(rep_both.applied && rep_both.effective_priority == 15 && rep_both.client_applied && rep_both.client_effective_priority == 15, "qnx both rr:15");
            auto r = elev_both->submit(Order{1, 0, 10000, 10002, 5, 1});
            check(r.reason == Reason::Filled && r.position == 5, "qnx elevated both submit");
        }

        // FR-36: Verify priority inheritance enabled vs _NTO_CHF_FIXED_PRIORITY disabled
        {
            SchedConfig sc_inh{SchedPolicy::Rr, 18, SchedScope::Client, false, 0, 0};
            auto t_inh = make_transport(true, Limits{}, sc_inh);
            auto r = t_inh->submit(Order{1, 0, 10000, 10002, 5, 1});
            check(r.reason == Reason::Filled, "qnx prio inh fill");
            auto rep_inh = t_inh->sched_report();
            check(rep_inh.observed_server_prio_max == 18, "qnx server inherited prio 18 during MsgReceive");
        }
        {
            SchedConfig sc_fix{SchedPolicy::Rr, 18, SchedScope::Client, true, 0, 0};
            auto t_fix = make_transport(true, Limits{}, sc_fix);
            auto r = t_fix->submit(Order{1, 0, 10000, 10002, 5, 1});
            check(r.reason == Reason::Filled, "qnx fixed prio fill");
            auto rep_fix = t_fix->sched_report();
            check(rep_fix.fixed_priority && rep_fix.observed_server_prio_max == rep_fix.effective_priority && rep_fix.observed_server_prio_max < 18, "qnx fixed prio stayed fixed");
        }
    }

    // FR-35: Timeout before execution AND timeout after execution before reply -> UnknownOutcome -> fail-closed
    {
        SchedConfig sc_to{SchedPolicy::Default, -1, SchedScope::Server, false, 20, 0};
        auto tr = make_transport(native_available(), Limits{}, sc_to);
        auto ok = tr->submit_checked(Order{1, 0, 10000, 10002, 5, 1});
        check(ok.outcome == OutcomeClass::ConfirmedExecution && ok.result.position == 5, "pre-timeout fill");
        tr->inject_hang_ms(120, false);
        auto unk = tr->submit_checked(Order{2, 1, 10000, 10002, 5, 1});
        check(unk.outcome == OutcomeClass::UnknownOutcome && tr->uncertain_halted(), "timeout before exec yields UnknownOutcome");
        auto blocked = tr->submit_checked(Order{3, 2, 10000, 10002, 5, 1});
        check(blocked.outcome == OutcomeClass::ServiceUnavailable, "post-timeout blocked fail-closed");
    }
    if (!native_available()) {
        // Host deterministic test for timeout AFTER execution but BEFORE reply
        SchedConfig sc_to{SchedPolicy::Default, -1, SchedScope::Server, false, 20, 0};
        auto tr = make_transport(false, Limits{}, sc_to);
        tr->inject_hang_ms(120, true);
        auto unk = tr->submit_checked(Order{1, 0, 10000, 10002, 5, 1});
        check(unk.outcome == OutcomeClass::UnknownOutcome && tr->uncertain_halted(), "timeout after exec yields UnknownOutcome");
        auto blocked = tr->submit_checked(Order{2, 1, 10000, 10002, 5, 1});
        check(blocked.outcome == OutcomeClass::ServiceUnavailable, "post-exec timeout blocks further fills");
    }

    // FR-34: Genuine watchdog latch enforcement across execution & restart (zero fills after halt)
    {
        const std::string lpath = "tradert_test_wd.latch";
        std::remove(lpath.c_str());
        SchedConfig sc_l{};
        sc_l.latch_file = lpath;
        auto tr1 = make_transport(native_available(), Limits{}, sc_l);
        auto ok = tr1->submit_checked(Order{1, 0, 10000, 10002, 5, 1});
        check(ok.outcome == OutcomeClass::ConfirmedExecution && ok.result.position == 5, "pre-latch fill");
        WatchdogLatch::engage(lpath, "watchdog_missed_heartbeats");
        auto halted = tr1->submit_checked(Order{2, 1, 10000, 10002, 5, 1});
        check(halted.outcome == OutcomeClass::ServiceUnavailable, "watchdog latch blocks active client");
        // Even a freshly restarted transport with the same latch file must remain fail-closed
        auto tr2 = make_transport(native_available(), Limits{}, sc_l);
        auto still_halted = tr2->submit_checked(Order{3, 2, 10000, 10002, 5, 1});
        check(still_halted.outcome == OutcomeClass::ServiceUnavailable, "watchdog latch persists across restart");
        // Explicit authorized recovery clears latch
        check_throws([&] { WatchdogLatch::authorized_clear(lpath, ""); }, "empty auth clear rejected");
        WatchdogLatch::authorized_clear(lpath, "operator_verified_recovery");
        auto resumed = tr2->submit_checked(Order{4, 3, 10000, 10002, 5, 1});
        check(resumed.outcome == OutcomeClass::ConfirmedExecution, "authorized recovery resumes fills");
        std::remove(lpath.c_str());
    }

    // FR-37: Bounded duplicate order_id prevention
    {
        Engine dup_eng(Limits{}, 64);
        auto r1 = dup_eng.process(Order{42, 0, 10000, 10002, 5, 1});
        check(r1.reason == Reason::Filled && r1.position == 5, "dedup first fill");
        auto r2 = dup_eng.process(Order{42, 1, 10000, 10002, 5, 1});
        check(r2.reason == Reason::Duplicate && r2.fill_price == 0 && r2.position == 5, "dedup blocks duplicate");
    }

    // FR-38: Durable write-ahead INTENT/COMMIT/REJECT journal, restart restoration, crash-mid-tx, corruption & write-failure
    {
        const std::string jpath = "tradert_test_journal.tmp";
        std::remove(jpath.c_str());
        {
            StateJournal j(jpath);
            j.append_intent(1, 1, 5);
            j.append_commit(1, 1, 5, 10002, 5);
            j.append_intent(2, 1, 50);
            j.append_reject(2, "QUANTITY");
            j.append_intent(3, 1, 5);
            j.append_commit(3, 1, 5, 10002, 10);
        }
        auto rec = StateJournal::recover(jpath);
        check(rec.ok && !rec.fail_closed && rec.recovered_position == 10 && rec.committed_entries == 2, "journal clean INTENT/COMMIT/REJECT recover");

        // Verify durable startup restoration into Engine (position + durable duplicate prevention across restart!)
        SchedConfig sc_rec{};
        sc_rec.dedup_window = 64;
        sc_rec.initial_position = rec.recovered_position;
        sc_rec.initial_committed_ids.assign(rec.committed_ids.begin(), rec.committed_ids.end());
        auto restored = make_transport(false, Limits{}, sc_rec);
        auto dup_after_restart = restored->submit(Order{1, 10, 10000, 10002, 5, 1});
        check(dup_after_restart.reason == Reason::Duplicate && dup_after_restart.position == 10, "durable dedup blocks id=1 after restart");
        auto next_fill = restored->submit(Order{4, 11, 10000, 10002, 5, 1});
        check(next_fill.reason == Reason::Filled && next_fill.position == 15, "restored position continues from 10 -> 15");

        // Crash right after INTENT (before COMMIT/REJECT) -> must fail closed!
        {
            StateJournal j(jpath);
            j.append_intent(5, 1, 5);
        }
        auto rec_crash = StateJournal::recover(jpath);
        check(!rec_crash.ok && rec_crash.fail_closed && rec_crash.has_uncertain && rec_crash.pending_intent_id == 5, "unresolved INTENT fails closed");

        // Explicit reconciliation clears unresolved intent
        {
            StateJournal j(jpath);
            j.append_reconciled(10, "operator_verified");
        }
        auto rec_ok = StateJournal::recover(jpath);
        check(rec_ok.ok && !rec_ok.fail_closed && rec_ok.recovered_position == 10, "journal explicit reconcile");

        // Corrupt/truncated line -> must fail closed
        {
            std::ofstream bad(jpath, std::ios::app);
            bad << "COMMIT 6 1 5 10002 15 deadbeef\n";
        }
        auto rec_bad = StateJournal::recover(jpath);
        check(!rec_bad.ok && rec_bad.fail_closed && rec_bad.has_corruption, "journal corruption fails closed");
        std::remove(jpath.c_str());

        // Unwritable journal path -> throws cleanly
        check_throws([] { StateJournal j("/nonexistent_dir_tradert_xyz/j.log"); }, "unwritable journal fails closed");
    }

    // FR-43 & FR-48: Bounded FlightRecorder wrap, pre/post incident window freeze, dropped count & overhead
    {
        FlightRecorder bb(16, 4);
        for (int i = 1; i <= 25; ++i) {
            bb.record(BlackBoxEventType::RequestDone, i, 500, i, 10, 0);
            if (i == 20) bb.trigger_incident("TEST_INCIDENT");
        }
        check(bb.triggered() && bb.frozen(), "blackbox froze after post_window");
        check(bb.stored_count() == 16, "blackbox bounded at capacity 16");
        check(bb.dropped_events() > 0, "blackbox tracks dropped events accurately");
        auto snap = bb.snapshot();
        check(snap.size() == 16 && snap.back().request_id == 24, "blackbox captured 4 post-incident events");
        const std::string bpath = "tradert_test_blackbox.json";
        bb.export_json(bpath, "engine_test", platform_name(), "direct", 1000);
        std::ifstream bf(bpath);
        check(bf.good(), "blackbox exported JSON");
        bf.close();
        std::remove(bpath.c_str());

        // Measure hot-path FlightRecorder overhead (20,000 events)
        FlightRecorder perf_bb(2048, 256);
        const auto t0 = std::chrono::steady_clock::now();
        for (int i = 1; i <= 20000; ++i) {
            perf_bb.record(BlackBoxEventType::RequestDone, i, 100, 0, -1, 0);
        }
        const auto t1 = std::chrono::steady_clock::now();
        auto ns_per_rec = std::chrono::duration_cast<std::chrono::nanoseconds>(t1 - t0).count() / 20000;
        std::cout << "BlackBox record overhead: ~" << ns_per_rec << " ns/event (dropped=" << perf_bb.dropped_events() << ")\n";
    }
}

int main() {
    try {
        suite(false);
        if (native_available()) suite(true);
        test_profiles_stress_and_sched();
        std::cout << "Risk tests PASS\n";
        return 0;
    } catch (const std::exception& e) {
        std::cerr << e.what() << '\n';
        return 1;
    }
}
