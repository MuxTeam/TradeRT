# Architecture — Phase 1 Baseline & Phase 2 Competitive Laboratory

TradeRT keeps a lean, dependency-free architecture: one C++17 replay/benchmark binary (`tradert`), one C++17 unit test binary (`engine_test`), and Python stdlib tools (`import_mt5.py`, `verify_run.py`, `report.py`, and planned `benchmark.py`). No backend web server, database, cloud service, AI, matching order book, or frontend framework.

## System Dataflow (Phase 1 Implemented + Phase 2 Planned Extensions)

```mermaid
flowchart LR
    MT5["MT5 US100.cash Ticks (private, scale=100)"] --> IMPORT["tools/import_mt5.py"]
    FIX["data/sample_ticks.csv (synthetic)"] --> REPLAY["tradert CLI (C++17)"]
    IMPORT --> REPLAY

    subgraph P2_CTRL["Phase 2 Execution Controls (Planned)"]
        MODE["Replay Controller (fast / paced / burst / crisis)"]
        STRESS["Bounded CPU Stress Workers (auto-stop)"]
        KS["Kill-Switch & Recovery Schedule"]
    end

    MODE --> REPLAY
    STRESS -. "controlled load" .-> TRANSPORT
    KS --> ENGINE

    REPLAY --> TRANSPORT{"Transport"}
    TRANSPORT --> DIRECT["Direct Call (control)"]
    TRANSPORT --> IPC["QNX Native IPC (MsgSend/Receive/Reply + optional SCHED_FIFO/RR)"]
    DIRECT --> ENGINE["Shared Deterministic Risk Engine (Limits + KillSwitch)"]
    IPC --> ENGINE

    ENGINE --> AUDIT["Frozen v1 Event CSV (16 cols)"]
    REPLAY -. "optional" .-> META["Run Metadata JSON (--meta-out)"]

    AUDIT --> BENCH["tools/benchmark.py (8-Experiment Matrix + SLA + Verdicts)"]
    META -.-> BENCH
    AUDIT --> VERIFY["tools/verify_run.py (Independent Audit)"]
    AUDIT --> REPORT["tools/report.py (Standalone Offline HTML Dashboard)"]
    META -.-> REPORT
```

## Module Boundaries & Status

| Module | Owner | Status | Responsibility |
|---|---|---|---|
| `include/engine.hpp`, `src/engine.cpp` | Person 1 | Implemented (Phase 2: KillSwitch + profiles planned) | Shared domain types (`Tick`, `Order`, `Limits`, `Result`), zero-I/O bounded integer risk checks, simulated fill, and planned deterministic `KillSwitch` state machine. |
| `include/transport.hpp`, `src/transport.cpp`, `src/riskd.cpp`, `src/watchdog.cpp` | Person 1 | Implemented & Verified (QNX 8.0.0) | `Direct`, QNX `Native` (`--sched-scope`, `--fixed-priority`, `TimerTimeout` fail-closed), FR-29 `tradert_riskd` (`name_attach`/`native-proc`), and FR-34 `tradert_watchdog` (QNX native pulse/timer health monitor). |
| `include/journal.hpp`, `src/journal.cpp`, `include/workload.hpp`, `examples/ipc_ping_demo.cpp` | Person 1 | Implemented & Verified (Host + QNX 8.0.0) | FR-37/38 bounded dedup & CRC32 append-only fail-closed journal; FR-40/48 reusable `WorkloadSpec` and domain-neutral `ipc_ping_demo` with BlackBox recording. |
| `include/blackbox.hpp`, `scripts/blackbox.py`, `tests/test_blackbox.py` | Person 1 | Implemented & Verified (Host + Existing QNX Artifacts) | FR-43..48 bounded circular `FlightRecorder` (~35 ns/event), unsynchronized clock-domain kernel trace correlation, evidence-based incident diagnosis, portable synthetic failure packages & replay, and multi-run `validate-fix`. |
| `scripts/analyze_qnx_trace.py`, `scripts/advise_config.py`, `scripts/reproduce.py` | Person 1 | Implemented & Verified | FR-28 QNX kernel trace analyzer, FR-39 rule-based configuration advisor, FR-41/42 one-command reproduction & public-safe evidence manifest. |
| `src/main.cpp` | Person 1 | Implemented (Phase 2: replay/burst/stress/meta planned) | CSV loader, deterministic workload generator, `--max-*` risk limits, `steady_clock` timing, v1 CSV output; Phase 2 adds optional paced/burst/crisis replay, bounded CPU stress module, kill-switch triggers, and `--meta-out` JSON sidecar. |
| `tests/engine_test.cpp` | Person 1 | Implemented (Phase 2 tests planned) | Deterministic unit/boundary tests across default and NASDAQ limits (both direct and native on QNX); Phase 2 adds kill-switch, recovery, stress-lifecycle, and scheduling tests. |
| `tools/import_mt5.py` | Person 1 | Implemented | Exact integer MT5 tick normalization (`scale = 10^digits`), OHLC rejection, carry-forward sparse quotes. |
| `tools/benchmark.py` | Person 2 | Planned (Phase 2B) | Automated runner for the 8-experiment matrix, multi-repetition stats (p50/p95/p99/max/mean/variability/throughput), multi-budget SLA evaluation, and rule-based PASS/FAIL verdicts. |
| `tools/verify_run.py` | Person 2 | Implemented (Phase 2: configurable limits & kill-switch planned) | Independent invariant & equivalence verifier; Phase 2 adds `--max-*` and kill-switch audit support. |
| `tools/report.py` | Person 2 | Implemented (Phase 2: 13-section terminal dashboard planned) | Standalone offline HTML dashboard (zero external scripts/CDNs) expanded with 13 financial-terminal comparison and timeline sections. |
| `scripts/verify_host.py` | Shared | Implemented | Cross-platform host acceptance gate (CMake build, `ctest`, Python `unittest`, replay, audit, report, native host refusal). |
| `scripts/build_qnx.sh` | Person 1 | Implemented | QNX SDP 8.0 `q++` cross-compilation for `tradert` and `engine_test`. |

## Planned Offline Financial-Terminal Dashboard Sections (FR-11, FR-24..27)
All rendered into standalone offline HTML using only Python stdlib + inline SVG/CSS/JS, clearly separating actual measurements, configured SLA targets, synthetic data, and historical data:
1. Executive performance overview
2. Market price and order timeline
3. Normal (idle) vs stressed CPU comparison
4. Default vs elevated QNX scheduling priority comparison
5. Direct vs native IPC comparison
6. Latency distribution and percentile charts (p50/p95/p99/max/mean/variability)
7. Configurable multi-budget SLA analysis
8. Automatic benchmark PASS/FAIL verdicts
9. Risk rejection breakdown
10. Position history
11. Emergency kill-switch activation & recovery events
12. Risk scenario comparison
13. Environment, checksum, and reproducibility evidence

## Explicit Scope Restrictions (Non-Goals)
No live broker execution, AI/ML models, databases, cloud backend, exchange matching order book, trading strategy optimization or PnL claims, React/Node frontend frameworks, or architectural rewrites.
