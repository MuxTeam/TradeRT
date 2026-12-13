#include "blackbox.hpp"
#include "journal.hpp"
#include "stress.hpp"
#include "transport.hpp"
#include <algorithm>
#include <chrono>
#include <cmath>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <sstream>
#include <stdexcept>
#include <string>
#include <thread>
#include <vector>

using namespace tradert;

static std::int64_t parse_int(const std::string& s) {
    size_t n = 0;
    auto x = std::stoll(s, &n);
    if (n != s.size()) throw std::runtime_error("Invalid integer: " + s);
    return x;
}

static double parse_double(const std::string& s) {
    size_t n = 0;
    auto x = std::stod(s, &n);
    if (n != s.size() || !std::isfinite(x)) throw std::runtime_error("Invalid number: " + s);
    return x;
}

static std::vector<Tick> load_ticks(const std::string& path) {
    std::ifstream f(path);
    if (!f) throw std::runtime_error("Cannot open input");
    std::string line;
    if (!std::getline(f, line)) throw std::runtime_error("Empty input");
    if (!line.empty() && line.back() == '\r') line.pop_back();
    if (line != "ts_ms,bid_ticks,ask_ticks") throw std::runtime_error("Invalid CSV header");
    std::vector<Tick> ticks;
    while (std::getline(f, line)) {
        if (!line.empty() && line.back() == '\r') line.pop_back();
        if (line.empty()) continue;
        std::stringstream ss(line);
        std::string a, b, c;
        if (!std::getline(ss, a, ',') || !std::getline(ss, b, ',') || !std::getline(ss, c) || c.find(',') != std::string::npos)
            throw std::runtime_error("Invalid tick row");
        Tick t{parse_int(a), parse_int(b), parse_int(c)};
        if (t.ts_ms < 0 || t.bid <= 0 || t.ask < t.bid || t.ask > max_price || (!ticks.empty() && t.ts_ms < ticks.back().ts_ms))
            throw std::runtime_error("Invalid or unordered tick");
        if (ticks.size() >= 1000000) throw std::runtime_error("Input exceeds 1 million ticks");
        ticks.push_back(t);
    }
    if (ticks.empty()) throw std::runtime_error("No ticks");
    return ticks;
}

static std::string json_escape(const std::string& s) {
    std::string out;
    out.reserve(s.size() + 4);
    for (char c : s) {
        if (c == '"' || c == '\\') { out.push_back('\\'); out.push_back(c); }
        else if (c == '\n') out += "\\n";
        else if (c == '\r') out += "\\r";
        else if (c == '\t') out += "\\t";
        else out.push_back(c);
    }
    return out;
}

struct Stats {
    std::int64_t p50 = 0, p95 = 0, p99 = 0, max_v = 0;
    double mean = 0.0;
};

static Stats compute_stats(std::vector<std::int64_t> vals) {
    Stats st;
    if (vals.empty()) return st;
    std::sort(vals.begin(), vals.end());
    const size_t n = vals.size();
    auto pct = [&](int q) {
        size_t idx = (n * static_cast<size_t>(q) + 99) / 100;
        if (idx > 0) --idx;
        if (idx >= n) idx = n - 1;
        return vals[idx];
    };
    st.p50 = pct(50);
    st.p95 = pct(95);
    st.p99 = pct(99);
    st.max_v = vals.back();
    long double sum = 0;
    for (auto v : vals) sum += static_cast<long double>(v);
    st.mean = static_cast<double>(sum / static_cast<long double>(n));
    return st;
}

struct KillTransition {
    std::int64_t run;
    std::int64_t tick_index;
    std::int64_t order_id;
    std::string action;
};

int main(int argc, char** argv) {
    try {
        std::vector<std::string> pos;
        std::string profile_name = "default";
        Limits limits{};
        bool set_profile = false, set_order = false, set_pos = false, set_spread = false, set_notional = false;
        std::int64_t ov_order = 0, ov_pos = 0, ov_spread = 0, ov_notional = 0;

        StressConfig stress_cfg{};
        bool set_sw = false, set_si = false, set_sd = false, set_spri = false;

        SchedConfig sched_cfg{};
        bool set_spol = false, set_sprio = false, set_sscope = false, set_timeout = false, set_dedup = false;
        std::string service_name = "tradert_riskd";
        bool set_svc = false;

        std::string fault_type = "none";
        std::int64_t fault_at_tick = -1;
        std::int64_t fault_delay_ms = 50;
        std::string fault_out;
        std::string journal_path;
        std::string blackbox_out;
        size_t blackbox_cap = 2048;
        size_t blackbox_post = 256;
        std::int64_t reconcile_pos = 0;
        bool set_ftype = false, set_fat = false, set_fdelay = false, set_fout = false, set_journal = false, set_latch = false, set_reconcile = false, set_bb = false, set_bbcap = false, set_bbpost = false;

        std::string replay_mode = "fast";
        double replay_speed = 1.0;
        std::int64_t burst_rate = 10000;
        std::int64_t burst_count = 500;
        std::int64_t burst_seed = 42;
        bool set_rmode = false, set_rspeed = false, set_brate = false, set_bcount = false, set_bseed = false;

        std::int64_t kill_at_tick = -1;
        std::int64_t recover_at_tick = -1;
        bool set_kill = false, set_recover = false;

        std::string meta_out;
        bool set_meta = false;

        constexpr std::int64_t max_notional_bound = max_price * max_quantity;

        for (int i = 1; i < argc; ++i) {
            std::string arg = argv[i];
            if (arg == "--fixed-priority") {
                sched_cfg.fixed_priority = true;
            } else if (arg.rfind("--", 0) == 0) {
                std::string key = arg, val;
                auto eq = arg.find('=');
                if (eq != std::string::npos) {
                    key = arg.substr(0, eq);
                    val = arg.substr(eq + 1);
                } else {
                    if (i + 1 >= argc) throw std::runtime_error("Missing value for " + key);
                    val = argv[++i];
                }
                auto dup = [&](bool& flag) {
                    if (flag) throw std::runtime_error("Duplicate " + key);
                    flag = true;
                };
                if (key == "--risk-profile") { dup(set_profile); profile_name = val; limits = limits_for_profile(val); }
                else if (key == "--max-order") { dup(set_order); ov_order = parse_int(val); }
                else if (key == "--max-position") { dup(set_pos); ov_pos = parse_int(val); }
                else if (key == "--max-spread") { dup(set_spread); ov_spread = parse_int(val); }
                else if (key == "--max-notional") { dup(set_notional); ov_notional = parse_int(val); }
                else if (key == "--stress-workers") { dup(set_sw); stress_cfg.workers = static_cast<int>(parse_int(val)); }
                else if (key == "--stress-intensity") { dup(set_si); stress_cfg.intensity = static_cast<int>(parse_int(val)); }
                else if (key == "--stress-duration-ms") { dup(set_sd); stress_cfg.duration_ms = parse_int(val); }
                else if (key == "--stress-priority") { dup(set_spri); stress_cfg.priority = static_cast<int>(parse_int(val)); }
                else if (key == "--sched-policy") { dup(set_spol); sched_cfg.policy = parse_sched_policy(val); }
                else if (key == "--sched-priority") { dup(set_sprio); sched_cfg.priority = static_cast<int>(parse_int(val)); }
                else if (key == "--sched-scope") { dup(set_sscope); sched_cfg.scope = parse_sched_scope(val); }
                else if (key == "--ipc-timeout-ms") { dup(set_timeout); sched_cfg.ipc_timeout_ms = parse_int(val); }
                else if (key == "--dedup-window") { dup(set_dedup); sched_cfg.dedup_window = static_cast<size_t>(parse_int(val)); }
                else if (key == "--service-name") { dup(set_svc); service_name = val; }
                else if (key == "--fault-type") { dup(set_ftype); fault_type = val; }
                else if (key == "--fault-at-tick") { dup(set_fat); fault_at_tick = parse_int(val); }
                else if (key == "--fault-delay-ms") { dup(set_fdelay); fault_delay_ms = parse_int(val); }
                else if (key == "--fault-out") { dup(set_fout); fault_out = val; }
                else if (key == "--journal") { dup(set_journal); journal_path = val; }
                else if (key == "--latch-file") { dup(set_latch); sched_cfg.latch_file = val; }
                else if (key == "--reconcile-pos") { dup(set_reconcile); reconcile_pos = parse_int(val); }
                else if (key == "--blackbox-out") { dup(set_bb); blackbox_out = val; }
                else if (key == "--blackbox-capacity") { dup(set_bbcap); blackbox_cap = static_cast<size_t>(parse_int(val)); }
                else if (key == "--blackbox-post") { dup(set_bbpost); blackbox_post = static_cast<size_t>(parse_int(val)); }
                else if (key == "--replay-mode") { dup(set_rmode); replay_mode = val; }
                else if (key == "--replay-speed") { dup(set_rspeed); replay_speed = parse_double(val); }
                else if (key == "--burst-rate") { dup(set_brate); burst_rate = parse_int(val); }
                else if (key == "--burst-count") { dup(set_bcount); burst_count = parse_int(val); }
                else if (key == "--burst-seed") { dup(set_bseed); burst_seed = parse_int(val); }
                else if (key == "--kill-at-tick") { dup(set_kill); kill_at_tick = parse_int(val); }
                else if (key == "--recover-at-tick") { dup(set_recover); recover_at_tick = parse_int(val); }
                else if (key == "--meta-out") { dup(set_meta); meta_out = val; }
                else throw std::runtime_error("Unknown option: " + key);
            } else {
                pos.push_back(arg);
            }
        }

        if (pos.size() < 2 || pos.size() > 6) {
            std::cerr << "Usage: tradert input.csv output.csv [direct|native] [repeat=1] [budget_us=1000] [source=synthetic|historical]"
                         " [--risk-profile default|nasdaq|nasdaq-tight|nasdaq-stress]"
                         " [--max-order N] [--max-position N] [--max-spread N] [--max-notional N]"
                         " [--stress-workers N] [--stress-intensity 1..100] [--stress-duration-ms N]"
                         " [--sched-policy default|fifo|rr] [--sched-priority 1..31]"
                         " [--replay-mode fast|paced|burst|crisis] [--replay-speed F]"
                         " [--burst-rate N] [--burst-count N] [--burst-seed N]"
                         " [--kill-at-tick N] [--recover-at-tick N] [--meta-out path.json]\n";
            return 2;
        }

        if (set_order) limits.max_order = ov_order;
        if (set_pos) limits.max_position = ov_pos;
        if (set_spread) limits.max_spread = ov_spread;
        if (set_notional) limits.max_notional = ov_notional;

        if (limits.max_order < 1 || limits.max_order > max_quantity ||
            limits.max_position < 1 || limits.max_position > max_quantity ||
            limits.max_spread < 0 || limits.max_spread > max_price ||
            limits.max_notional < 1 || limits.max_notional > max_notional_bound)
            throw std::runtime_error("Invalid risk limits");

        if (replay_mode != "fast" && replay_mode != "paced" && replay_mode != "burst" && replay_mode != "crisis")
            throw std::runtime_error("Invalid replay mode (expected fast|paced|burst|crisis)");
        if (replay_speed <= 0.0 || replay_speed > 1e9)
            throw std::runtime_error("Invalid replay speed");
        if (burst_rate < 1 || burst_rate > 1000000 || burst_count < 1 || burst_count > 100000)
            throw std::runtime_error("Invalid burst rate/count");
        if ((set_kill && kill_at_tick < 0) || (set_recover && recover_at_tick < 0))
            throw std::runtime_error("Kill/recover tick index must be nonnegative");
        if (set_recover && !set_kill)
            throw std::runtime_error("--recover-at-tick requires --kill-at-tick");
        if (set_kill && set_recover && recover_at_tick <= kill_at_tick)
            throw std::runtime_error("--recover-at-tick must be greater than --kill-at-tick");

        std::string mode = pos.size() > 2 ? pos[2] : (native_available() ? "native" : "direct");
        if (mode != "native" && mode != "direct" && mode != "native-proc") throw std::runtime_error("Invalid mode");
        const std::string csv_mode = (mode == "native-proc") ? "native" : mode;
        auto repeat = pos.size() > 3 ? parse_int(pos[3]) : 1;
        auto budget = pos.size() > 4 ? parse_int(pos[4]) : 1000;
        std::string source = pos.size() > 5 ? pos[5] : "synthetic";
        if (repeat < 1 || repeat > 10000 || budget < 1 || budget > 1000000000 || (source != "synthetic" && source != "historical"))
            throw std::runtime_error("Invalid repeat/budget/source");

        auto ticks = load_ticks(pos[0]);
        if (ticks.size() * static_cast<unsigned long long>(repeat) > 2000000)
            throw std::runtime_error("Too many events");

        // In crisis mode, default kill/recover schedule if not explicitly provided
        if (replay_mode == "crisis" && !set_kill && ticks.size() >= 3) {
            kill_at_tick = static_cast<std::int64_t>(ticks.size() / 3);
            recover_at_tick = static_cast<std::int64_t>((2 * ticks.size()) / 3);
        }

        // Precompute deterministic burst window start using burst_seed
        size_t burst_len = std::min(ticks.size(), static_cast<size_t>(burst_count));
        size_t burst_start = 0;
        if (ticks.size() > burst_len) {
            std::uint64_t s = static_cast<std::uint64_t>(burst_seed) ^ 0x9e3779b97f4a7c15ULL;
            s ^= s << 13; s ^= s >> 7; s ^= s << 17;
            burst_start = static_cast<size_t>(s % (ticks.size() - burst_len));
        }
        const size_t burst_end = burst_start + burst_len;
        const bool measure_queue = (replay_mode != "fast");

        struct Event { Order o; Result r; std::int64_t ns; std::int64_t run; };
        std::vector<Event> events;
        events.reserve(ticks.size() * static_cast<size_t>(repeat));
        std::vector<std::int64_t> queue_delays;
        if (measure_queue) queue_delays.reserve(ticks.size() * static_cast<size_t>(repeat));
        std::vector<KillTransition> transitions;

        // FR-38: Startup journal validation & verified state restoration BEFORE accepting any orders
        std::unique_ptr<StateJournal> journal;
        if (set_journal) {
            std::ifstream probe(journal_path);
            bool has_existing = probe.good() && probe.peek() != std::ifstream::traits_type::eof();
            probe.close();
            if (has_existing) {
                auto rec = StateJournal::recover(journal_path);
                if (rec.has_corruption) {
                    throw std::runtime_error("Fail-closed: corrupt journal cannot be restored: " + rec.detail);
                }
                if (rec.fail_closed) {
                    if (!set_reconcile) {
                        throw std::runtime_error("Fail-closed: uncertain/unresolved journal state (" + rec.detail + "); pass --reconcile-pos N after external verification");
                    }
                    journal = std::make_unique<StateJournal>(journal_path);
                    journal->append_reconciled(reconcile_pos, "explicit_operator_reconcile");
                    sched_cfg.initial_position = reconcile_pos;
                } else {
                    sched_cfg.initial_position = rec.recovered_position;
                    sched_cfg.initial_committed_ids.assign(rec.committed_ids.begin(), rec.committed_ids.end());
                    journal = std::make_unique<StateJournal>(journal_path);
                }
            } else {
                journal = std::make_unique<StateJournal>(journal_path);
            }
        }

        bool fault_triggered = false;
        std::int64_t fault_detect_ms = -1;
        std::int64_t fault_pos_before = sched_cfg.initial_position;
        std::int64_t fault_pos_after = sched_cfg.initial_position;
        bool fault_pos_unknown = false;
        size_t fault_affected = 0;
        std::string fault_outcome = "NONE";
        bool fault_halted = false;

        std::unique_ptr<FlightRecorder> blackbox;
        if (set_bb) blackbox = std::make_unique<FlightRecorder>(blackbox_cap, blackbox_post);

        SchedReport last_sched{};
        CpuStress stress(stress_cfg);
        const auto wall_start = std::chrono::steady_clock::now();

        for (std::int64_t run = 1; run <= repeat && !fault_halted; ++run) {
            auto transport = (mode == "native-proc")
                ? make_proc_transport(service_name, sched_cfg)
                : make_transport(mode == "native", limits, sched_cfg);
            const auto run_start = std::chrono::steady_clock::now();
            const std::int64_t first_ts = ticks[0].ts_ms;
            auto scheduled_time = run_start;
            const auto burst_interval = std::chrono::nanoseconds(1000000000LL / burst_rate);
            const auto calm_interval = burst_interval * 4;

            for (size_t i = 0; i < ticks.size(); ++i) {
                const auto idx = static_cast<std::int64_t>(i);
                const auto next_order_id = static_cast<std::int64_t>(events.size() + 1);

                if (kill_at_tick == idx) {
                    transport->set_kill_switch(true);
                    transitions.push_back({run, idx, next_order_id, "ACTIVATE"});
                }
                if (recover_at_tick == idx) {
                    transport->set_kill_switch(false);
                    transitions.push_back({run, idx, next_order_id, "RECOVER"});
                }

                const auto& t = ticks[i];
                const int pattern = static_cast<int>(i % 8);
                Order o{next_order_id, t.ts_ms, t.bid, t.ask, pattern == 4 ? 50 : 5,
                        (pattern == 5 || pattern == 6 || pattern == 7) ? -1 : 1};

                // FR-33: Controlled deterministic fault injection
                if (fault_type != "none" && run == 1 && idx == fault_at_tick) {
                    fault_triggered = true;
                    fault_pos_before = events.empty() ? 0 : events.back().r.position;
                    if (fault_type == "delay") {
                        transport->inject_delay_ms(fault_delay_ms);
                    } else if (fault_type == "unresponsive") {
                        transport->inject_hang_ms(fault_delay_ms);
                    } else if (fault_type == "duplicate" && !events.empty()) {
                        o.id = events.back().o.id;
                    } else if (fault_type == "out-of-order") {
                        o.ts_ms = -1;
                    } else if (fault_type == "drop-tick") {
                        ++fault_affected;
                        fault_outcome = "TICK_DROPPED_NO_FILL";
                        fault_pos_after = fault_pos_before;
                        fault_detect_ms = 0;
                        continue;
                    }
                }

                if (measure_queue) {
                    if (replay_mode == "paced") {
                        double offset_ns = static_cast<double>(t.ts_ms - first_ts) * 1e6 / replay_speed;
                        scheduled_time = run_start + std::chrono::nanoseconds(static_cast<std::int64_t>(offset_ns));
                    } else { // burst or crisis
                        if (i > 0) {
                            bool in_burst = (i >= burst_start && i < burst_end);
                            scheduled_time += in_burst ? burst_interval : calm_interval;
                        }
                    }
                    auto now_before = std::chrono::steady_clock::now();
                    if (now_before < scheduled_time) {
                        std::this_thread::sleep_until(scheduled_time);
                        now_before = std::chrono::steady_clock::now();
                    }
                    auto qd = std::chrono::duration_cast<std::chrono::nanoseconds>(now_before - scheduled_time).count();
                    queue_delays.push_back(qd > 0 ? qd : 0);
                }

                if (journal) journal->append_intent(o.id, o.side, o.qty);
                const auto start = std::chrono::steady_clock::now();
                auto out_res = transport->submit_checked(o);
                const auto stop = std::chrono::steady_clock::now();
                auto ns = std::chrono::duration_cast<std::chrono::nanoseconds>(stop - start).count();

                if (out_res.outcome == OutcomeClass::UnknownOutcome || out_res.outcome == OutcomeClass::ServiceUnavailable) {
                    if (journal) journal->append_uncertain(o.id);
                    if (blackbox) {
                        blackbox->record(
                            out_res.outcome == OutcomeClass::UnknownOutcome ? BlackBoxEventType::TimeoutUnknown : BlackBoxEventType::WatchdogEvent,
                            o.id, ns, fault_pos_before, sched_cfg.priority, 2);
                        blackbox->trigger_incident(outcome_class_name(out_res.outcome));
                    }
                    fault_detect_ms = ns / 1000000;
                    fault_outcome = outcome_class_name(out_res.outcome);
                    fault_affected = ticks.size() - i;
                    fault_pos_unknown = (out_res.outcome == OutcomeClass::UnknownOutcome);
                    fault_pos_after = fault_pos_before;
                    fault_halted = true;
                    break;
                }
                if (blackbox) {
                    bool is_miss = ns > budget * 1000;
                    blackbox->record(
                        is_miss ? BlackBoxEventType::LatencyMiss : BlackBoxEventType::RequestDone,
                        o.id, ns, out_res.result.position, sched_cfg.priority, is_miss ? 1 : 0);
                    if (is_miss && !blackbox->triggered()) {
                        blackbox->trigger_incident("LATENCY_BUDGET_VIOLATION");
                    }
                }
                if (fault_triggered && run == 1 && idx == fault_at_tick) {
                    fault_detect_ms = ns / 1000000;
                    fault_outcome = outcome_class_name(out_res.outcome);
                    fault_affected = 1;
                    fault_pos_after = out_res.result.position;
                }
                if (journal) {
                    if (out_res.result.reason == Reason::Filled) {
                        journal->append_commit(o.id, o.side, o.qty, out_res.result.fill_price, out_res.result.position);
                    } else {
                        journal->append_reject(o.id, reason_name(out_res.result.reason));
                    }
                }
                events.push_back({o, out_res.result, ns, run});
            }
            last_sched = transport->sched_report();
        }

        const auto wall_stop = std::chrono::steady_clock::now();
        stress.stop();
        const double wall_ms = std::chrono::duration<double, std::milli>(wall_stop - wall_start).count();
        const double throughput = wall_ms > 0.0 ? (static_cast<double>(events.size()) * 1000.0 / wall_ms) : 0.0;

        std::ofstream out(pos[1]);
        if (!out) throw std::runtime_error("Cannot write output");
        out << "platform,mode,source,run,order_id,ts_ms,side,qty,bid_ticks,ask_ticks,result,fill_ticks,position,latency_ns,budget_us,deadline_miss\n";
        size_t filled = 0, misses = 0;
        size_t c_inv = 0, c_spr = 0, c_qty = 0, c_not = 0, c_pos = 0, c_ks = 0, c_dup = 0;
        std::vector<std::int64_t> latencies;
        latencies.reserve(events.size());

        for (const auto& e : events) {
            const auto& o = e.o;
            const auto& r = e.r;
            bool miss = e.ns > budget * 1000;
            latencies.push_back(e.ns);
            misses += miss;
            switch (r.reason) {
                case Reason::Filled: ++filled; break;
                case Reason::Invalid: ++c_inv; break;
                case Reason::Spread: ++c_spr; break;
                case Reason::Quantity: ++c_qty; break;
                case Reason::Notional: ++c_not; break;
                case Reason::Position: ++c_pos; break;
                case Reason::KillSwitch: ++c_ks; break;
                case Reason::Duplicate: ++c_dup; break;
            }
            out << platform_name() << ',' << csv_mode << ',' << source << ',' << e.run << ',' << o.id << ',' << o.ts_ms
                << ',' << (o.side == 1 ? "BUY" : "SELL") << ',' << o.qty << ',' << o.bid << ',' << o.ask << ','
                << reason_name(r.reason) << ',' << r.fill_price << ',' << r.position << ',' << e.ns << ','
                << budget << ',' << miss << '\n';
        }
        out.close();
        if (!out) throw std::runtime_error("Output write failed");

        if (set_meta) {
            auto lat_st = compute_stats(latencies);
            auto qd_st = compute_stats(queue_delays);
            std::ofstream mf(meta_out);
            if (!mf) throw std::runtime_error("Cannot write metadata JSON: " + meta_out);
            mf << std::fixed << std::setprecision(3);
            mf << "{\n"
               << "  \"platform\": \"" << json_escape(platform_name()) << "\",\n"
               << "  \"mode\": \"" << json_escape(csv_mode) << "\",\n"
               << "  \"transport_mode\": \"" << json_escape(mode) << "\",\n"
               << "  \"source\": \"" << json_escape(source) << "\",\n"
               << "  \"repeat\": " << repeat << ",\n"
               << "  \"budget_us\": " << budget << ",\n"
               << "  \"replay_mode\": \"" << json_escape(replay_mode) << "\",\n"
               << "  \"replay_speed\": " << replay_speed << ",\n"
               << "  \"limits\": {\n"
               << "    \"profile\": \"" << json_escape(profile_name) << "\",\n"
               << "    \"max_order\": " << limits.max_order << ",\n"
               << "    \"max_position\": " << limits.max_position << ",\n"
               << "    \"max_spread\": " << limits.max_spread << ",\n"
               << "    \"max_notional\": " << limits.max_notional << "\n"
               << "  },\n"
               << "  \"scheduling\": {\n"
               << "    \"requested_policy\": \"" << json_escape(last_sched.requested_policy) << "\",\n"
               << "    \"requested_priority\": " << last_sched.requested_priority << ",\n"
               << "    \"scope\": \"" << json_escape(last_sched.scope) << "\",\n"
               << "    \"fixed_priority\": " << (last_sched.fixed_priority ? "true" : "false") << ",\n"
               << "    \"effective_policy\": \"" << json_escape(last_sched.effective_policy) << "\",\n"
               << "    \"effective_priority\": " << last_sched.effective_priority << ",\n"
               << "    \"applied\": " << (last_sched.applied ? "true" : "false") << ",\n"
               << "    \"client_effective_policy\": \"" << json_escape(last_sched.client_effective_policy) << "\",\n"
               << "    \"client_effective_priority\": " << last_sched.client_effective_priority << ",\n"
               << "    \"client_applied\": " << (last_sched.client_applied ? "true" : "false") << ",\n"
               << "    \"observed_server_prio_min\": " << last_sched.observed_server_prio_min << ",\n"
               << "    \"observed_server_prio_max\": " << last_sched.observed_server_prio_max << ",\n"
               << "    \"note\": \"" << json_escape(last_sched.note) << "\"\n"
               << "  },\n"
               << "  \"stress\": {\n"
               << "    \"workers\": " << stress_cfg.workers << ",\n"
               << "    \"intensity\": " << stress_cfg.intensity << ",\n"
               << "    \"duration_ms\": " << stress_cfg.duration_ms << ",\n"
               << "    \"elapsed_ms\": " << stress.elapsed_ms() << ",\n"
               << "    \"iterations\": " << stress.iterations() << "\n"
               << "  },\n"
               << "  \"burst\": {\n"
               << "    \"rate\": " << burst_rate << ",\n"
               << "    \"count\": " << burst_len << ",\n"
               << "    \"seed\": " << burst_seed << ",\n"
               << "    \"window_start\": " << burst_start << ",\n"
               << "    \"window_end\": " << burst_end << "\n"
               << "  },\n"
               << "  \"kill_switch\": {\n"
               << "    \"kill_at_tick\": " << kill_at_tick << ",\n"
               << "    \"recover_at_tick\": " << recover_at_tick << ",\n"
               << "    \"transitions\": [";
            for (size_t k = 0; k < transitions.size(); ++k) {
                const auto& tr = transitions[k];
                if (k > 0) mf << ",";
                mf << "\n      {\"run\": " << tr.run << ", \"tick_index\": " << tr.tick_index
                   << ", \"order_id\": " << tr.order_id << ", \"action\": \"" << tr.action << "\"}";
            }
            if (!transitions.empty()) mf << "\n    ";
            mf << "]\n"
               << "  },\n"
               << "  \"summary\": {\n"
               << "    \"events\": " << events.size() << ",\n"
               << "    \"filled\": " << filled << ",\n"
               << "    \"rejected\": " << (events.size() - filled) << ",\n"
               << "    \"budget_misses\": " << misses << ",\n"
               << "    \"wall_clock_ms\": " << wall_ms << ",\n"
               << "    \"throughput_ops_per_sec\": " << throughput << ",\n"
               << "    \"reasons\": {\n"
               << "      \"FILLED\": " << filled << ",\n"
               << "      \"INVALID\": " << c_inv << ",\n"
               << "      \"SPREAD\": " << c_spr << ",\n"
               << "      \"QUANTITY\": " << c_qty << ",\n"
               << "      \"NOTIONAL\": " << c_not << ",\n"
               << "      \"POSITION\": " << c_pos << ",\n"
               << "      \"KILL_SWITCH\": " << c_ks << "\n"
               << "    }\n"
               << "  },\n"
               << "  \"submit_latency_ns\": {\n"
               << "    \"p50\": " << lat_st.p50 << ",\n"
               << "    \"p95\": " << lat_st.p95 << ",\n"
               << "    \"p99\": " << lat_st.p99 << ",\n"
               << "    \"max\": " << lat_st.max_v << ",\n"
               << "    \"mean\": " << lat_st.mean << "\n"
               << "  },\n"
               << "  \"queue_delay_ns\": {\n"
               << "    \"measured\": " << (measure_queue ? "true" : "false") << ",\n"
               << "    \"p50\": " << qd_st.p50 << ",\n"
               << "    \"p95\": " << qd_st.p95 << ",\n"
               << "    \"p99\": " << qd_st.p99 << ",\n"
               << "    \"max\": " << qd_st.max_v << ",\n"
               << "    \"mean\": " << qd_st.mean << "\n"
               << "  }\n"
               << "}\n";
            mf.close();
            if (!mf) throw std::runtime_error("Metadata JSON write failed");
        }

        if (set_fout) {
            std::ofstream ff(fault_out);
            if (!ff) throw std::runtime_error("Cannot write fault JSON: " + fault_out);
            ff << "{\n"
               << "  \"fault_type\": \"" << json_escape(fault_type) << "\",\n"
               << "  \"fault_at_tick\": " << fault_at_tick << ",\n"
               << "  \"fault_delay_ms\": " << fault_delay_ms << ",\n"
               << "  \"ipc_timeout_ms\": " << sched_cfg.ipc_timeout_ms << ",\n"
               << "  \"triggered\": " << (fault_triggered ? "true" : "false") << ",\n"
               << "  \"detection_latency_ms\": " << fault_detect_ms << ",\n"
               << "  \"affected_requests\": " << fault_affected << ",\n"
               << "  \"position_before\": " << fault_pos_before << ",\n"
               << "  \"position_after\": " << (fault_pos_unknown ? std::string("null") : std::to_string(fault_pos_after)) << ",\n"
               << "  \"position_state\": \"" << (fault_pos_unknown ? "UNKNOWN_SERVER_STATE" : "VERIFIED") << "\",\n"
               << "  \"position_preserved\": " << ((!fault_pos_unknown && fault_pos_before == fault_pos_after) ? "true" : "false") << ",\n"
               << "  \"outcome_classification\": \"" << json_escape(fault_outcome) << "\",\n"
               << "  \"halted_fail_closed\": " << (fault_halted ? "true" : "false") << "\n"
               << "}\n";
        }

        if (blackbox) {
            blackbox->export_json(blackbox_out, "tradert", platform_name(), mode, budget);
        }

        std::cout << "Platform=" << platform_name() << " mode=" << mode << " source=" << source
                  << " events=" << events.size() << " filled=" << filled
                  << " rejected=" << (events.size() - filled) << " budget_misses=" << misses
                  << (fault_halted ? " status=HALTED_FAIL_CLOSED" : "") << '\n';
        return 0;
    } catch (const std::exception& e) {
        std::cerr << e.what() << '\n';
        return 1;
    }
}
