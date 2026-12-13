# Functional and Non-Functional Requirements (Phase 2 — 32 FRs)

**Baseline**: `main` (`a50e0b4`, Phase 2B merged). **Status legend**: `Implemented & Verified` = verified on host, CI, and QNX 8.0.0 target; `Implemented (Host Verified)` = verified on host & CI; `Deferred (P2 Optional)` = intentionally omitted to preserve architecture stability. P0 = mandatory; P1 = product improvements after P0; P2 = optional technical differentiation.

## Phase 1 Baseline Requirements (FR-01 – FR-14, Preserved)

| ID | Requirement | Priority | Owner | Dependencies | Acceptance | Status |
|---|---|---|---|---|---|---|
| FR-01 | MT5 tick CSV normalization & provenance | P0 | 1 | — | Exact integer prices, relative ms, sparse quotes carried forward; reject OHLC | Implemented & Verified (100k `US100.cash`) |
| FR-02 | Ordered quote replay | P0 | 1 | FR-01 | One order per tick, reject unordered/invalid inputs | Implemented & Verified |
| FR-03 | Deterministic buy/sell stimuli | P0 | 1 | FR-02 | Repeatable IDs and sides | Implemented & Verified |
| FR-04 | Quantity/invalid order check | P0 | 1 | FR-03 | Invalid and oversize tests pass | Implemented & Verified |
| FR-05 | Position limits | P0 | 1 | FR-04 | Reject without changing position | Implemented & Verified |
| FR-06 | Spread/notional limits | P0 | 1 | FR-04 | Reject with distinct reason; configurable `--max-*` CLI overrides preserve defaults | Implemented & Verified |
| FR-07 | Simulated execution | P0 | 1 | FR-04..06 | Buy at ask, sell at bid; no external orders | Implemented & Verified |
| FR-08 | Native QNX IPC | P0 | 1 | QNX SDP 8.0 | Cross-build and run native `ChannelCreate`/`MsgSend`/`MsgReceive`/`MsgReply` suite on QNX 8.0 | Implemented & Verified (QNX 8.0.0 x86_64) |
| FR-09 | Monotonic order-path timing | P0 | 1 | FR-07 | Measured ns via `steady_clock`, documented interval excluding file I/O | Implemented & Verified |
| FR-10 | CSV audit | P0 | 1 | FR-07, FR-09 | All attempts have frozen v1 columns: reason, position, latency, provenance | Implemented & Verified |
| FR-11 | Offline report | P0 | 2 | FR-10 | Open standalone HTML without network | Implemented & Verified (`examples/qnx_dashboard.html`) |
| FR-12 | Latency percentiles | P0 | 2 | FR-10 | Nearest-rank p50/p95/p99/max calculated from all rows | Implemented & Verified |
| FR-13 | Direct/native comparison | P1 | Both | FR-08, FR-11 | Same QNX target, workload and budget; actual reports side by side | Implemented & Verified (QNX 8.0.0 x86_64) |
| FR-14 | Budget miss analysis | P0 | Both | FR-09, FR-12 | Count measured latency > `budget_us * 1000` | Implemented & Verified |

## Phase 2 Competitive Requirements (FR-15 – FR-32)

### P0 — Competitive Core

| ID | Requirement | Priority | Owner | Dependencies | Acceptance | Status |
|---|---|---|---|---|---|---|
| FR-15 | Controlled and bounded CPU stress generation | P0 | 1 | POSIX/C++17 threads | Configurable worker count, intensity, and hard max duration; automatic termination, clean thread join/resource cleanup, reproducible config, safe CPU bounds | Implemented & Verified (Host + QNX 8.0.0) |
| FR-16 | Configurable QNX thread scheduling policy and priority | P0 | 1 | FR-08 | Supports default vs elevated (`SCHED_FIFO`/`SCHED_RR`) policy & priority via QNX APIs; reports requested vs effective policy/priority; explicit privilege-error handling; starvation safeguard | Implemented & Verified (QNX 8.0.0 `rr:10` vs `rr:15`, 5× reps) |
| FR-17 | Optional timestamp-paced market replay | P0 | 1 | FR-02 | Preserves as-fast-as-possible default; optional paced mode follows `ts_ms` deltas with configurable speed multiplier; separates arrival/queue delay from submit latency | Implemented & Verified (Host + QNX 8.0.0) |
| FR-18 | Reproducible market burst simulation | P0 | 1 | FR-17 | Controlled high-intensity order bursts configured by burst rate/window/seed (distinct from repeat counts); deterministic sequence across runs | Implemented & Verified (Host + QNX 8.0.0) |
| FR-19 | Emergency kill switch preventing new simulated executions | P0 | 1 | FR-05, FR-07 | Explicit activation blocks all subsequent valid orders with distinct `KILL_SWITCH` reason, `fill_ticks=0`, and unchanged position; never auto-closes positions or executes external trades | Implemented & Verified (Host + QNX 8.0.0) |
| FR-20 | Explicit and controlled recovery from kill-switch state | P0 | 1 | FR-19 | Explicit recovery restores normal risk evaluation; activation/recovery transitions recorded in run metadata; deterministic unit tests cover active, rejected, and recovered states | Implemented & Verified (Host + QNX 8.0.0) |
| FR-22 | Benchmark execution under controlled CPU load | P0 | 2 | FR-15 | `tools/benchmark.py` executes equivalent idle vs loaded multi-repetition workloads, collects latency/throughput/variability metrics, and verifies clean stress teardown | Implemented & Verified |
| FR-23 | Default versus elevated scheduling priority comparison | P0 | 2 | FR-16, FR-22 | Executes identical loaded QNX workloads under default vs elevated scheduling; reports requested/effective priorities and actual measured deltas without assuming speedup | Implemented & Verified (5× interleaved reps) |
| FR-24 | Multiple configurable latency-budget analyses | P0 | 2 | FR-12, FR-14 | Evaluates multiple configurable SLA budgets (50/100/250/500/1000 us) across all measured rows without dropping warm-up samples | Implemented & Verified |
| FR-30 | Reproducible market crisis demonstration | P0 | Both | FR-18, FR-19, FR-20 | End-to-end scripted crisis scenario combining burst/spread shock, kill-switch activation, position-preserving rejects, and controlled recovery on QNX/host | Implemented & Verified (100k `US100.cash` QNX direct=native) |
| FR-32 | Independent correctness verification of new functionality | P0 | 2 | FR-15..20 | `tools/verify_run.py` supports configurable `--max-*` limits, `KILL_SWITCH` transitions, metadata JSON validation, and deterministic equivalence | Implemented & Verified (1,232,000 baseline events audited) |

### P1 — Product Improvements

| ID | Requirement | Priority | Owner | Dependencies | Acceptance | Status |
|---|---|---|---|---|---|---|
| FR-21 | Configurable risk scenario profiles | P1 | 1 | FR-04..06 | Named presets + `--max-*` overrides (`default`, `nasdaq`, `nasdaq-tight`, `nasdaq-stress`) comparing fill/reject distributions and position history without PnL claims | Implemented & Verified (Host + QNX 8.0.0) |
| FR-25 | Automatic benchmark PASS/FAIL verdicts | P1 | 2 | FR-24, FR-32 | Deterministic PASS/FAIL evaluation against explicit configured SLA & correctness criteria, clearly separated from raw measurements | Implemented & Verified (7/7 PASS) |
| FR-26 | Interactive market and order replay timeline | P1 | 2 | FR-11, FR-17 | Standalone offline HTML timeline showing bid/ask quotes (redacted/normalized for public distribution), fills, rejects, position trajectory, and kill-switch markers | Implemented & Verified |
| FR-27 | Risk scenario comparison dashboard | P1 | 2 | FR-11, FR-21 | Offline side-by-side comparison of limits, fill/reject breakdowns, and position history across profiles | Implemented & Verified |
| FR-31 | English QNX Codelab and developer tutorial | P1 | 2 | FR-08, FR-22, FR-23 | Reproducible English tutorial (`docs/CODELAB.md`) covering architecture, SDP 8.0 setup, native IPC, cross-build, QNX target run, risk/stress/priority experiments, and dashboard interpretation | Implemented & Verified (`docs/CODELAB.md`) |

### P2 — Optional Technical Differentiation (Cut First If Needed)

| ID | Requirement | Priority | Owner | Dependencies | Acceptance | Status |
|---|---|---|---|---|---|---|
| FR-28 | QNX kernel tracing and latency investigation | P2 | 1 | FR-08 | `tracelogger` / `traceprinter` + `scripts/analyze_qnx_trace.py` JSON summaries of dispatch & IPC intervals | Implemented & Verified (`trace_def_summary.json`, `trace_both_summary.json`, `pi_inh/pi_fix`) |
| FR-29 | Separate-process risk service isolation | P2 | 1 | FR-08 | `tradert_riskd` (`name_attach`) + fail-closed `native-proc` (`name_open`/`MsgSend`), preserving `direct`/`native` modes | Implemented & Verified (QNX 8.0.0: 100k equiv + fail-closed PASS) |

## Phase 3 Grand Prize Reliability & QNX Laboratory Requirements (FR-33 – FR-42)

| ID | Requirement | Priority | Owner | Dependencies | Acceptance | Status |
|---|---|---|---|---|---|---|
| FR-33 | Chaos Engineering Lab (controlled local fault injection) | P0 | 1 | FR-08, FR-35 | Configurable local fault injection (`delay`, `unresponsive`, `duplicate`, `out-of-order`, `drop-tick`, `riskd` kill) with timing, detection latency, position integrity, and structured JSON fault output | Implemented & Verified (Host + QNX 8.0.0) |
| FR-34 | QNX Native Watchdog | P0 | 1 | FR-29, FR-35 | Independent `tradert_watchdog` using QNX `ChannelCreate`/`SIGEV_PULSE_INIT`/`timer_create(CLOCK_MONOTONIC)`/`MsgReceivePulse`/`TimerTimeout`+`MsgSend`; explicit `STARTING->HEALTHY->DEGRADED->HALTED_SAFE` transitions and JSON log | Implemented & Verified (QNX 8.0.0: `HALTED_SAFE` in ~200 ms after `kill -9`) |
| FR-35 | IPC Timeout and Fail-Closed Protection | P0 | 1 | FR-08 | Bounded `TimerTimeout(CLOCK_MONOTONIC, _NTO_TIMEOUT_SEND\|_NTO_TIMEOUT_REPLY)`, explicit QNX unblock-channel semantics, 4 outcome classes (`CONFIRMED_EXECUTION`, `CONFIRMED_REJECTION`, `UNKNOWN_OUTCOME`, `SERVICE_UNAVAILABLE`), never retries unknown outcome, halts fail-closed | Implemented & Verified (Host + QNX 8.0.0 `ETIMEDOUT` in 31 ms) |
| FR-36 | QNX Priority Inheritance Laboratory | P0 | 1 | FR-16, FR-28 | Opt-in `--fixed-priority` (`_NTO_CHF_FIXED_PRIORITY`), live server priority sampling during `MsgReceive`, 5× interleaved priority inversion experiment (client `rr:18`, server `rr:10`, stress `rr:14`) + kernel traces | Implemented & Verified (QNX 8.0.0: `3.8` vs `670.4` misses; `srv_during_ipc=18` vs `10`) |
| FR-37 | Bounded Duplicate Prevention | P1 | 1 | FR-04 | Opt-in `--dedup-window N` ring/set in `Engine` rejecting duplicate `order_id`s with `DUPLICATE` and zero position mutation | Implemented & Verified (Host + QNX 8.0.0 `engine_test`) |
| FR-38 | Append-Only State Recovery Journal | P1 | 1 | FR-35, FR-37 | Lightweight CRC32 append-only `StateJournal` (`COMMIT`/`UNCERTAIN`/`RECONCILED`); fails closed on corruption or uncertain outcomes; requires explicit reconciliation; never silently resets position | Implemented & Verified (Host + QNX 8.0.0 `engine_test`) |
| FR-39 | Rule-Based Configuration Advisor | P1 | 1 | FR-22..25 | Pure Python stdlib `scripts/advise_config.py` ranking verified summaries against user constraints, explaining recommendations, returning `INSUFFICIENT_EVIDENCE`/`NO_SUITABLE_CONFIGURATION`, explicit QEMU non-generalization disclosure | Implemented & Verified |
| FR-40 | Universal Workload Testing | P1 | 1 | FR-08, FR-35 | Reusable `include/workload.hpp` (`WorkloadSpec`) + domain-neutral `examples/ipc_ping_demo.cpp` verified on host & QNX 8.0.0 (`5,000` native pings, `p50=17.12 µs`, `p99=106.34 µs`, `0` misses) | Implemented & Verified (Host + QNX 8.0.0) |
| FR-41 | One-Command Reproduction | P0 | 1 | FR-01..40 | Pure Python stdlib `scripts/reproduce.py` (`--mode host` & `--mode qnx`); builds, generates synthetic data, runs tests/benchmarks/faults/advisor/report with zero private data or QNX redistribution | Implemented & Verified (`Host reproduction PASS`) |
| FR-42 | Reproducible Evidence Package | P0 | 1 | FR-41 | Machine-readable public-safe `results/evidence_package/manifest.json` with Git SHA, compiler, OS, dataset SHA-256, commands, output SHA-256s, test/fault/benchmark summaries, and limitations | Implemented & Verified |

**Total Functional Requirements**: **42** (14 Phase 1 + 18 Phase 2 + 10 Phase 3 — **42/42 Implemented & Verified**).

## Non-Functional Requirements (NFR-01 – NFR-09)
- **NFR-01**: Single-command host build/test (`python scripts/verify_host.py`); C++17 stdlib + QNX native APIs, Python stdlib, CMake, and standalone offline HTML only.
- **NFR-02**: No live order execution; no account credentials, QNX SDK binaries, QNX OS images, or restricted broker data in Git.
- **NFR-03**: No dynamic allocation or disk I/O inside measured direct engine logic; IPC, queue delay, and wall-clock throughput measured and reported separately. No hard-real-time guarantee from QEMU.
- **NFR-04**: Strict input and resource bounds (max 1M ticks, max 2M events, bounded stress worker count/intensity/duration, bounded integer arithmetic).
- **NFR-05**: QNX native IPC and QNX scheduling APIs compiled conditionally (`__QNXNTO__`); host direct path works on Windows/Linux; native mode refuses non-QNX execution.
- **NFR-06**: Reproducible tests, checksummed inputs/binaries, and exact platform/architecture/version/scope evidence.
- **NFR-07**: English demo, report, dashboard, and Codelab; concise documentation.
- **NFR-08**: Shared foundation gate validates full audit, deterministic workload, and host refusal of native mode; Linux/Windows GitHub Actions CI required.
- **NFR-09**: Strict compliance with the accepted QNX non-commercial license; never present host results as QNX evidence or claim QNX validation before actual target execution succeeds.
