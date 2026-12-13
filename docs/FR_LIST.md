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

| ID | Requirement | Priority | Implementation | Unit Tested | Integration Tested | QNX Target Verified | Status |
|---|---|---|---|---|---|---|---|
| FR-33 | Chaos Engineering Lab | P0 | `src/main.cpp`, `src/transport.cpp`, `src/riskd.cpp` | Yes (`engine_test`) | Yes (`reproduce.py`) | Yes (Phase 3 QNX `qnx_fault_*.json`) | Verified (Host + QNX 8.0.0) |
| FR-34 | QNX Native Watchdog & Enforced Halt | P0 | `src/watchdog.cpp`, `include/watchdog_latch.hpp`, `src/riskd.cpp` | Yes (`engine_test` latch + restart) | Yes (`reproduce.py` latch halt) | Partial (Phase 3 `wd_fault.json` verified; Phase 3.1 live QNX latch enforcement pending runtime auth) | Host Integration Verified; QNX Latch Pending Auth |
| FR-35 | IPC Timeout & Fail-Closed Protection | P0 | `src/transport.cpp` (`TimerTimeout`), `src/main.cpp` | Yes (`engine_test`: pre/post-exec timeout) | Yes (`reproduce.py`: `position_after=null`) | Yes (Phase 3 QNX `ETIMEDOUT` in 31 ms) | Verified (Host + QNX 8.0.0) |
| FR-36 | QNX Priority Inheritance Lab | P0 | `src/transport.cpp` (`_NTO_CHF_FIXED_PRIORITY`), `src/stress.cpp` | Yes (`engine_test` prio 18 vs 10) | Yes (5× interleaved matrix) | Yes (QNX 8.0.0: `3.8` vs `670.4` misses + traces) | Verified (QNX 8.0.0) |
| FR-37 | Bounded & Durable Duplicate Prevention | P1 | `include/engine.hpp`, `src/engine.cpp` (`--dedup-window`) | Yes (`engine_test` session + restart) | Yes (`reproduce.py` journal restart) | Yes (Phase 3 QNX `engine_test`; durable restart host-verified) | Verified (Host + QNX Unit) |
| FR-38 | Durable Write-Ahead State Recovery Journal | P1 | `include/journal.hpp`, `src/journal.cpp` (`fsync`/`_commit`), `src/main.cpp` | Yes (`engine_test`: INTENT/COMMIT/REJECT/crash/CRC/write-fail) | Yes (`reproduce.py` + CLI `--reconcile-pos`) | Cross-compiled; Phase 3.1 live QNX restart pending runtime auth | Host Integration Verified; QNX Runtime Pending Auth |
| FR-39 | Rule-Based Configuration Advisor | P1 | `scripts/advise_config.py` | Yes (`reproduce.py`) | Yes (QNX summary + `--require-isolation` + `NO_SUITABLE`) | Host tool on QNX evidence | Verified |
| FR-40 | Universal Workload Testing | P1 | `include/workload.hpp`, `examples/ipc_ping_demo.cpp` | Yes (build + exec) | Yes (`reproduce.py`) | Yes (QNX 8.0.0: `5,000` pings, `p99=106.34 µs`, `0` misses) | Verified (Host + QNX 8.0.0) |
| FR-41 | One-Command Reproduction (`host` & `qnx`) | P0 | `scripts/reproduce.py` | Yes (`--mode host` & `--mode qnx` guard) | Yes (`Host reproduction PASS`) | `--mode qnx` automated; live target execution pending runtime auth | Host Verified; QNX Auto-Run Pending Auth |
| FR-42 | Reproducible Evidence Package | P0 | `scripts/reproduce.py` (`manifest.json`) | Yes | Yes (`results/evidence_package/manifest.json`) | Host synthetic manifest verified; QNX manifest schema ready | Verified (Public-Safe Synthetic) |

## Phase 4 BlackBox Incident Intelligence Requirements (FR-43 – FR-48)

| ID | Requirement | Priority | Implementation | Unit Tested | Integration Tested | QNX Target Verified | Status |
|---|---|---|---|---|---|---|---|
| FR-43 | Bounded Incident Flight Recorder | P0 | `include/blackbox.hpp`, `src/main.cpp` (`--blackbox-out`, `--blackbox-capacity`, `--blackbox-post`) | Yes (`engine_test`: wrap, drops, freeze, ~35 ns/event) | Yes (Demo C timeout capture + Demo E ping capture) | Cross-compiled (`q++` x86_64); live QNX runtime held pending runtime auth | Host Verified & QNX Cross-Compiled |
| FR-44 | Application & Kernel Event Correlation | P0 | `scripts/blackbox.py` (`diagnose` clock-domain correlation) | Yes (`tests/test_blackbox.py`) | Yes (Demo A on real QNX `pi_fix_1.json` + `pi_fix_trace_summary.json`) | Verified against existing genuine QNX 8.0.0 artifacts | Verified (Host + Existing QNX Artifacts) |
| FR-45 | Evidence-Based Incident Diagnosis | P0 | `scripts/blackbox.py` (`RULE_PRIORITY_INVERSION`, `RULE_IPC_TIMEOUT_UNKNOWN_OUTCOME`, `RULE_WATCHDOG_HALT`, `RULE_DEADLINE_VIOLATIONS`, etc.) | Yes (`tests/test_blackbox.py`) | Yes (Demos A, C, D, E with evidence, limitations & remediation) | Verified against existing genuine QNX 8.0.0 artifacts | Verified (Host + Existing QNX Artifacts) |
| FR-46 | Portable Failure Reproduction Package & Replay | P0 | `scripts/blackbox.py` (`package`, `replay` with strict schema/SHA-256 integrity rejection & `SYNTHETIC_FAULT_REPRODUCTION` scope) | Yes (`tests/test_blackbox.py`: valid + tampered + incompatible rejection) | Yes (Demo D synthetic package + `replay PASS`, zero private data) | Host synthetic verified; QNX binary cross-compiled | Verified (Public-Safe Synthetic, Frozen) |
| FR-47 | Before / After Fix Validation | P0 | `scripts/blackbox.py` (`validate-fix`: workload config, reason breakdown, dataset SHA-256, and row-by-row CSV decision-sequence hash) | Yes (`tests/test_blackbox.py`: valid + config/checksum/sequence mismatch rejection) | Yes (Demo B on 5× QNX `pi_fix_*.json` vs `pi_inh_*.json` -> `FIX_VALIDATED`) | Verified against existing genuine QNX 8.0.0 5× artifacts | Verified (Host + Existing QNX Artifacts, Frozen) |
| FR-48 | Reusable Application Integration Interface | P0 | Header-only `include/blackbox.hpp` (`FlightRecorder`, single-producer contract) + `examples/ipc_ping_demo.cpp` (`--blackbox-out`, `--fault-at`) | Yes (`engine_test` + `ipc_ping_demo`) | Yes (Demo E non-financial IPC ping capture & diagnosis) | Cross-compiled (`q++` x86_64); live QNX runtime held pending runtime auth | Host Verified & QNX Cross-Compiled (Frozen) |

**Total Functional Requirements (FEATURE FROZEN)**: **48 / 48** (`FR-01`–`FR-32` implemented & QNX-verified; `FR-33`, `FR-35`, `FR-36`, `FR-39`, `FR-40`, `FR-42`, `FR-44`, `FR-45`, `FR-46`, `FR-47` verified across host and/or existing genuine QNX 8.0.0 artifacts; `FR-34` live latch enforcement, `FR-38` durable startup recovery, `FR-41` `--mode qnx` live execution, and `FR-43`/`FR-48` live QNX execution are host-integration verified and QNX x86_64 cross-compiled, with new QNX target runtime execution held pending explicit runtime license authorization).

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
