# TradeRT BlackBox — Quick-Start & Verification Guide

**Real-Time Incident Intelligence for QNX · Detect. Diagnose. Reproduce. Validate.**

TradeRT BlackBox is a feature-frozen (48/48 FRs), zero-dependency C++17 + Python standard-library reliability and incident-intelligence laboratory for **QNX 8.0**, using financial pre-trade risk processing as its reference workload alongside a domain-neutral `ipc_ping_demo`.

---

## 1. Architecture Overview
```
Synthetic / Market Ticks ──▶ Transport (direct | QNX MsgSend | tradert_riskd)
                                │
                                ├─▶ Risk Engine (bounded int64, zero hot-path I/O)
                                ├─▶ FlightRecorder (include/blackbox.hpp, ~35 ns/event)
                                └─▶ CRC32 Write-Ahead Journal (INTENT → COMMIT/REJECT)
                                │
                                ▼
  scripts/blackbox.py (diagnose · package · replay · validate-fix) + tools/report.py
                                │
                                ▼
     13-Section Standalone Offline Engineering Dashboard (examples/qnx_dashboard.html)
```

---

## 2. One-Command Public-Safe Host Reproduction (No QNX or Private Data Required)
**Prerequisites**: CMake ≥ 3.16, C++17 compiler (`g++`, `clang++`, or MinGW-w64), Python 3.9+ (stdlib only).
```sh
python scripts/reproduce.py --mode host --out-dir results/evidence_package
```
This builds all host binaries, runs `ctest` (`engine_test`) and `unittest` (`13` Python tests), runs synthetic benchmarks and fault scenarios (delay, unresponsive timeout, duplicate, out-of-order, durable journal, enforced latch), executes the rule-based advisor, renders an offline report, and writes a SHA-256 `results/evidence_package/manifest.json`.

Fast regression gate only:
```sh
python scripts/verify_host.py
```

---

## 3. BlackBox Incident Intelligence Workflow
1. **Capture** (domain-neutral IPC ping example with injected 10 ms fault):
   ```sh
   ./build/host/ipc_ping_demo --direct --events 500 --budget-us 1000 \
     --fault-at 100 --fault-delay-ms 10 --blackbox-out results/ping_bb.json
   ```
2. **Diagnose** (transparent evidence-based rules + explicit unsynchronized clock-domain disclosure):
   ```sh
   python scripts/blackbox.py diagnose --blackbox results/ping_bb.json --output results/ping_diag.json
   ```
3. **Package & Replay** (SHA-256-verified synthetic fault package, zero private market data):
   ```sh
   python scripts/blackbox.py package --out-dir results/pkg_timeout --events 200 --seed 42 \
     --fault-type unresponsive --fault-at-tick 5 --fault-delay-ms 120 --ipc-timeout-ms 20
   python scripts/blackbox.py replay results/pkg_timeout --exe build/host/tradert --out-dir results/replay_out
   ```
4. **Validate Before/After Fix** (enforces workload config parity, reason breakdown, optional dataset SHA-256 & CSV decision-sequence hash):
   ```sh
   python scripts/blackbox.py validate-fix --before before_*.json --after after_*.json --output results/validation.json
   ```
5. **Inspect Offline Dashboard**: Open `examples/qnx_dashboard.html` in any modern browser (no internet required) and click **Next Step** in the Guided Demo bar.

---

## 4. Evidence & Verification Summary
| Evidence Scope | Verified Status | Key Result |
|---|---|---|
| Host Regression & BlackBox Suite | Verified (`verify_host.py`, `reproduce.py`) | CTest 1/1 + Python 13/13 PASS; `FlightRecorder` ~35 ns/event |
| QNX 8.0.0 Native IPC & 5× Priority Inheritance (QEMU TCG) | Previously verified (`docs/QNX_EVIDENCE.md`) | Misses `670.4 → 3.8` (`-99.43%`), p99 `151.69 → 54.80 µs` (`-63.87%`), throughput `17,789 → 66,042 ops/s` (`+271.26%`) |
| QNX 8.0.0 Watchdog, Timeout, Isolation & Ping | Previously verified (`docs/QNX_EVIDENCE.md`) | Watchdog `HALTED_SAFE` (~200 ms), `TimerTimeout` `UNKNOWN_OUTCOME` (31 ms), `ipc_ping_demo` 5,000 pings / 0 misses |
| Phase 3.1/4 Live QNX Target Runs | Cross-compiled (`q++` x86_64), live run pending | Held pending explicit non-commercial QNX runtime license confirmation |

---

## 5. Known Limitations & Compliance Disclosures
- **Simulation Only**: No live order execution, broker trading, or profitability claims.
- **QEMU TCG Emulation**: QNX 8.0.0 measurements under QEMU TCG demonstrate genuine microkernel IPC and scheduling behavior but do **not** establish bare-metal hard-real-time bounds.
- **Unsynchronized Clock Domains**: Application `steady_clock` and QNX `tracelogger` cycle counters are correlated at the aggregate run level (`clock_domains_synchronized: false`).
- **Synthetic vs Historical Replay**: Portable reproduction packages verify deterministic synthetic fault behavior (`SYNTHETIC_FAULT_REPRODUCTION`, `is_exact_historical_replay: false`).
- **Unresolved Blockers**: (1) Maintainer confirmation of QNX non-commercial runtime license scope (`product-type 12`); (2) Earlier Git object `141c83d:examples/qnx_dashboard.html` still contains downsampled historical quotes in Git history (`HEAD` and all public delivery artifacts contain zero raw broker quotes).
