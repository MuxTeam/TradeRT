# Functional and Non-Functional Requirements (Phase 2 — 32 FRs)

**Baseline**: `main` (`dc4e5a7`). **Status legend**: `Implemented (Host Tested)` = verified on host & CI; `Blocked (QNX Target)` = code ready, awaiting QNX SDP 8.0 / myQNX auth & target execution; `Planned` = Phase 2 specification approved before Phase 2B coding. P0 = mandatory; P1 = product improvements after P0; P2 = optional technical differentiation (must never delay P0 or submission).

## Phase 1 Baseline Requirements (FR-01 – FR-14, Preserved)

| ID | Requirement | Priority | Owner | Dependencies | Acceptance | Status |
|---|---|---|---|---|---|---|
| FR-01 | MT5 tick CSV normalization & provenance | P0 | 1 | — | Exact integer prices, relative ms, sparse quotes carried forward; reject OHLC | Implemented (Host Tested; 100k `US100.cash` validated) |
| FR-02 | Ordered quote replay | P0 | 1 | FR-01 | One order per tick, reject unordered/invalid inputs | Implemented (Host Tested) |
| FR-03 | Deterministic buy/sell stimuli | P0 | 1 | FR-02 | Repeatable IDs and sides | Implemented (Host Tested) |
| FR-04 | Quantity/invalid order check | P0 | 1 | FR-03 | Invalid and oversize tests pass | Implemented (Host Tested) |
| FR-05 | Position limits | P0 | 1 | FR-04 | Reject without changing position | Implemented (Host Tested) |
| FR-06 | Spread/notional limits | P0 | 1 | FR-04 | Reject with distinct reason; configurable `--max-*` CLI overrides preserve defaults | Implemented (Host Tested) |
| FR-07 | Simulated execution | P0 | 1 | FR-04..06 | Buy at ask, sell at bid; no external orders | Implemented (Host Tested) |
| FR-08 | Native QNX IPC | P0 | 1 | QNX SDP 8.0 | Cross-build and run native `ChannelCreate`/`MsgSend`/`MsgReceive`/`MsgReply` suite on QNX 8.0 | Blocked (QNX Target — myQNX auth/license) |
| FR-09 | Monotonic order-path timing | P0 | 1 | FR-07 | Measured ns via `steady_clock`, documented interval excluding file I/O | Implemented (Host Tested) |
| FR-10 | CSV audit | P0 | 1 | FR-07, FR-09 | All attempts have frozen v1 columns: reason, position, latency, provenance | Implemented (Host Tested) |
| FR-11 | Offline report | P0 | 2 | FR-10 | Open standalone HTML without network | Implemented (Host Tested) |
| FR-12 | Latency percentiles | P0 | 2 | FR-10 | Nearest-rank p50/p95/p99/max calculated from all rows | Implemented (Host Tested) |
| FR-13 | Direct/native comparison | P1 | Both | FR-08, FR-11 | Same QNX target, workload and budget; actual reports side by side | Blocked (QNX Target) |
| FR-14 | Budget miss analysis | P0 | Both | FR-09, FR-12 | Count measured latency > `budget_us * 1000` | Implemented (Host Tested) |

## Phase 2 Competitive Requirements (FR-15 – FR-32)

### P0 — Competitive Core

| ID | Requirement | Priority | Owner | Dependencies | Acceptance | Status |
|---|---|---|---|---|---|---|
| FR-15 | Controlled and bounded CPU stress generation | P0 | 1 | POSIX/C++17 threads | Configurable worker count, intensity, and hard max duration; automatic termination, clean thread join/resource cleanup, reproducible config, safe CPU bounds | Planned |
| FR-16 | Configurable QNX thread scheduling policy and priority | P0 | 1 | FR-08 | Supports default vs elevated (`SCHED_FIFO`/`SCHED_RR`) policy & priority via QNX APIs; reports requested vs effective policy/priority; explicit privilege-error handling; starvation safeguard | Planned |
| FR-17 | Optional timestamp-paced market replay | P0 | 1 | FR-02 | Preserves as-fast-as-possible default; optional paced mode follows `ts_ms` deltas with configurable speed multiplier; separates arrival/queue delay from submit latency | Planned |
| FR-18 | Reproducible market burst simulation | P0 | 1 | FR-17 | Controlled high-intensity order bursts configured by burst rate/window/seed (distinct from repeat counts); deterministic sequence across runs | Planned |
| FR-19 | Emergency kill switch preventing new simulated executions | P0 | 1 | FR-05, FR-07 | Explicit activation blocks all subsequent valid orders with distinct `KILL_SWITCH` reason, `fill_ticks=0`, and unchanged position; never auto-closes positions or executes external trades | Planned |
| FR-20 | Explicit and controlled recovery from kill-switch state | P0 | 1 | FR-19 | Explicit recovery restores normal risk evaluation; activation/recovery transitions recorded in run metadata; deterministic unit tests cover active, rejected, and recovered states | Planned |
| FR-22 | Benchmark execution under controlled CPU load | P0 | 2 | FR-15 | `tools/benchmark.py` executes equivalent idle vs loaded multi-repetition workloads, collects latency/throughput/variability metrics, and verifies clean stress teardown | Planned |
| FR-23 | Default versus elevated scheduling priority comparison | P0 | 2 | FR-16, FR-22 | Executes identical loaded QNX workloads under default vs elevated scheduling; reports requested/effective priorities and actual measured deltas without assuming speedup | Planned |
| FR-24 | Multiple configurable latency-budget analyses | P0 | 2 | FR-12, FR-14 | Evaluates multiple configurable SLA budgets (e.g., 50/100/250/500/1000 us) across all measured rows without dropping warm-up samples | Planned |
| FR-30 | Reproducible market crisis demonstration | P0 | Both | FR-18, FR-19, FR-20 | End-to-end scripted crisis scenario combining burst/spread shock, kill-switch activation, position-preserving rejects, and controlled recovery on QNX/host | Planned |
| FR-32 | Independent correctness verification of new functionality | P0 | 2 | FR-15..20 | `tools/verify_run.py` supports configurable `--max-*` limits, `KILL_SWITCH` transitions, and deterministic multi-run/direct-vs-native equivalence | Planned |

### P1 — Product Improvements

| ID | Requirement | Priority | Owner | Dependencies | Acceptance | Status |
|---|---|---|---|---|---|---|
| FR-21 | Configurable risk scenario profiles | P1 | 1 | FR-04..06 | Named presets + `--max-*` overrides (`default`, `nasdaq`, `tight`, `stress`) comparing fill/reject distributions and position history without PnL claims | Planned |
| FR-25 | Automatic benchmark PASS/FAIL verdicts | P1 | 2 | FR-24, FR-32 | Deterministic PASS/FAIL evaluation against explicit configured SLA & correctness criteria, clearly separated from raw measurements | Planned |
| FR-26 | Interactive market and order replay timeline | P1 | 2 | FR-11, FR-17 | Standalone offline HTML timeline showing bid/ask quotes, fills, rejects, position trajectory, and kill-switch markers with zero external dependencies | Planned |
| FR-27 | Risk scenario comparison dashboard | P1 | 2 | FR-11, FR-21 | Offline side-by-side comparison of limits, fill/reject breakdowns, and position history across profiles | Planned |
| FR-31 | English QNX Codelab and developer tutorial | P1 | 2 | FR-08, FR-22, FR-23 | Reproducible English tutorial (`docs/CODELAB.md`) covering architecture, SDP 8.0 setup, native IPC, cross-build, QNX target run, risk/stress/priority experiments, and dashboard interpretation | Planned |

### P2 — Optional Technical Differentiation (Cut First If Needed)

| ID | Requirement | Priority | Owner | Dependencies | Acceptance | Status |
|---|---|---|---|---|---|---|
| FR-28 | QNX kernel tracing and latency investigation | P2 | 1 | FR-08 | Optional `tracelogger` / instrumented kernel trace capture on QNX target documenting scheduling/IPC latency outliers | Planned (Optional) |
| FR-29 | Separate-process risk service isolation | P2 | 1 | FR-08 | Optional multi-process QNX `name_attach`/`name_open` client-server mode demonstrating process fault isolation beyond thread-level IPC | Planned (Optional) |

**Total Functional Requirements**: **32** (14 Phase 1 preserved + 18 Phase 2 added).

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
