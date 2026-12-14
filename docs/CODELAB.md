# TradeRT BlackBox — QNX 8.0 Developer Codelab (FR-31)

**Real-Time Incident Intelligence for QNX · Detect. Diagnose. Reproduce. Validate.**

This hands-on English tutorial walks QNX developers through building **TradeRT BlackBox**, running controlled QNX priority-inheritance experiments, integrating the zero-allocation `FlightRecorder` into a non-financial IPC application, diagnosing real-time incidents, creating portable synthetic reproduction packages, validating before/after fixes, and interpreting evidence honestly.

> **Honest Verification & Scope Disclosure**:
> - **Host-verified (public-safe synthetic data)**: C++17 engine, `FlightRecorder`, `scripts/blackbox.py`, `scripts/advise_config.py`, `scripts/reproduce.py --mode host`, and the 13-section offline dashboard (`examples/qnx_dashboard.html`).
> - **Live-verified on QNX 8.0.0 x86_64 (QEMU 11.1.0 TCG, 2 vCPU — all 48/48 FRs)**: Native IPC (`ChannelCreate`/`MsgSend`/`MsgReceive`/`MsgReply`), newly verified 2026-12-14 10-run Priority Inheritance suite with full 1,000,000-row CSV decision-sequence verification (`844.6 → 13.8` misses `-98.37%`, `418.77 → 91.50 µs` p99 `-78.15%`, `+268.79%` ops/s; distinct from earlier Phase 3 JSON-only baseline `670.4 → 3.8` misses), 4-way scheduling matrix, `tradert_riskd` isolation, FR-34 `tradert_watchdog` + enforced latch (`0` post-halt fills), FR-38 durable journal restart recovery, FR-41 `reproduce.py --mode qnx` (`PASS`), FR-43/48 live QNX `FlightRecorder` (`~252–297 ns/event`), `TimerTimeout`, `tracelogger`, and `ipc_ping_demo --native`.
> - **No hard-real-time guarantees from QEMU TCG** and **no live trading / profitability claims**.

---

## 1. Prerequisites & QNX SDP 8.0 Setup
1. **Host tools (required for public-safe host reproduction)**: CMake ≥ 3.16, C++17 compiler (`g++`, `clang++`, or MinGW-w64), Python 3.9+ (stdlib only), Git.
2. **Optional QNX target tools (for authorized QNX reproduction)**:
   - Register for a non-commercial **QNX Everywhere** license and install **QNX SDP 8.0** (e.g., `~/qnx800` on Linux or `%USERPROFILE%\qnx800` on Windows) plus **QEMU** (`qemu-system-x86_64`).
   - Initialize the environment and confirm `q++`:
     ```sh
     source ~/qnx800/qnxsdp-env.sh   # Windows: call %USERPROFILE%\qnx800\qnxsdp-env.bat
     q++ -V                          # Expect: 12.2.0,gcc_ntox86_64
     ```
   - Verify your intended runtime environment complies with your accepted QNX license before booting any target image.

---

## 2. QNX Native IPC Fundamentals & TradeRT Architecture
TradeRT uses financial pre-trade risk checking as its reference workload while keeping the IPC, fault-injection, and BlackBox layers reusable across any QNX service:

```
Market/Synthetic Input ─▶ Transport (direct | QNX native MsgSend | native-proc)
                             │
                             ├─▶ Risk Engine (bounded int64 math, zero hot-path I/O)
                             ├─▶ FlightRecorder (include/blackbox.hpp, ~35 ns/event)
                             └─▶ CRC32 Write-Ahead Journal (INTENT → COMMIT/REJECT)
```

- **QNX Synchronous Message Passing (`src/transport.cpp`, `#ifdef __QNXNTO__`)**:
  - `ChannelCreate(0)` enables native QNX priority inheritance by default; passing `_NTO_CHF_FIXED_PRIORITY` (`--fixed-priority`) disables inheritance so priority inversion can be measured directly.
  - `TimerTimeout(CLOCK_MONOTONIC, _NTO_TIMEOUT_SEND | _NTO_TIMEOUT_REPLY, ...)` bounds client waits and triggers `UNKNOWN_OUTCOME` fail-closed protection on expiry.
  - `_NTO_CHF_UNBLOCK` is intentionally omitted so a hung server cannot trap a timed-out client.
- **Separate-Process Isolation (`src/riskd.cpp`)**: Registers a named channel via `name_attach()`; clients connect via `name_open()` and fail closed on disconnect.
- **Native Watchdog (`src/watchdog.cpp`)**: Uses `timer_create` + QNX pulses (`MsgReceivePulse`) to transition `STARTING → HEALTHY → DEGRADED → HALTED_SAFE`.

---

## 3. One-Command Public-Safe Host Reproduction (No QNX or Private Data Required)
Run from the repository root:
```sh
python scripts/reproduce.py --mode host --out-dir results/evidence_package
```
This builds all host binaries, executes `ctest` (`engine_test`) and `unittest` (`13` Python tests), runs synthetic benchmarks, exercises delay/timeout/duplicate/out-of-order/journal/latch fault scenarios, runs the rule-based advisor, renders an offline HTML report, and writes a checksummed `results/evidence_package/manifest.json`.

For the fast regression gate only:
```sh
python scripts/verify_host.py
```

---

## 4. Priority Inheritance Experiment (FR-36)
Under 2-worker 90% CPU stress (`rr:14`) with a high-priority client (`rr:18`) and default server (`rr:10`), disabling QNX priority inheritance via `--fixed-priority` (`_NTO_CHF_FIXED_PRIORITY`) induces classic priority inversion.

Across **5 interleaved repetitions** on **QNX 8.0.0 x86_64 (QEMU TCG, 100,000 events)** — **Newly Verified 2026-12-14 10-Run Experiment** (full 1,000,000-row CSV decision-sequence SHA-256 `8cb1dafaabec02b8...` + dataset SHA-256 `969367536104c52e...` verified):
| Metric (Mean ± SD) | Fixed Priority (`_NTO_CHF_FIXED_PRIORITY`) | Native Priority Inheritance | Delta |
|---|---:|---:|---:|
| Observed Server Priority | `10..10` | `18..18` (inherited) | Elevated during IPC |
| Deadline Misses (`1000 µs`) | `844.6 ± 113.4` | `13.8 ± 9.1` | **`-98.37%`** |
| Submit `p99` Latency | `418.77 ± 194.47 µs` | `91.50 ± 18.48 µs` | **`-78.15%`** |
| Submit `max` Latency | `20,482.6 ± 2,007.5 µs` | `3,270.7 ± 1,080.9 µs` | **`-84.03%`** |
| Throughput | `14,022 ± 2,436 ops/s` | `51,711 ± 4,883 ops/s` | **`+268.79%`** |

*(Historical Phase 3 JSON-only baseline on 2026-12-13 without retained per-row CSVs measured `670.4 → 3.8` misses `-99.43%`, `151.69 → 54.80 µs` p99 `-63.87%`, and `17,789 → 66,042 ops/s` `+271.26%`. Prior 4-way scheduling runs also showed that elevating only the server to `rr:15` while leaving the client at `10` did **not** improve misses: `888.6` vs `875.8` misses.)*

---

## 5. Integrating BlackBox Into Your Own QNX Application (FR-43, FR-48)
`include/blackbox.hpp` is a single-header, zero-dependency C++17 recorder (`~35 ns/event` hot-path overhead, zero heap allocations in `record()`).

**Thread-safety contract**: `FlightRecorder` is a **single-producer, unsynchronized** recorder. Call `record()` / `trigger_incident()` from one producer thread only, and call `export_json()` after the loop quiesces.

Example (taken directly from `examples/ipc_ping_demo.cpp`):
```cpp
#include "blackbox.hpp"

tradert::FlightRecorder recorder(/*capacity=*/512, /*post_window=*/64);

// Inside the hot loop (O(1), noexcept, zero allocation):
recorder.record(
    miss ? tradert::BlackBoxEventType::LatencyMiss
         : tradert::BlackBoxEventType::RequestDone,
    request_id, latency_ns, payload_val, eff_priority, miss ? 1 : 0);
if (miss && !recorder.triggered()) {
    recorder.trigger_incident("GENERIC_IPC_DEADLINE_MISS");
}

// After loop completes (outside critical path):
recorder.export_json("blackbox.json", "ipc_ping_demo", platform, mode, budget_us);
```

Run the domain-neutral ping demo with an injected 10 ms fault:
```sh
./build/host/ipc_ping_demo --direct --events 500 --budget-us 1000 \
  --fault-at 100 --fault-delay-ms 10 --blackbox-out results/ipc_ping_bb.json
```

---

## 6. Evidence-Based Incident Diagnosis (FR-44, FR-45)
Correlate application metadata and optional QNX `tracelogger` summaries using transparent rules:
```sh
python scripts/blackbox.py diagnose \
  --app-meta results/qnx_p3/pi_fix_1.json \
  --trace-json results/qnx_p3/pi_fix_trace_summary.json \
  --output results/pi_diagnosis.json
```
- Detects `RULE_PRIORITY_INVERSION` with supporting evidence, confidence, limitations, and remediation.
- Explicitly sets `"clock_domains_synchronized": false` (`UNSYNCHRONIZED_DOMAINS_AGGREGATE_CORRELATION`) because `steady_clock` and QNX `cycles_per_sec` do not share a synchronized per-event anchor.

Diagnose the domain-neutral ping capture:
```sh
python scripts/blackbox.py diagnose \
  --blackbox results/ipc_ping_bb.json \
  --output results/ipc_ping_diagnosis.json
```

---

## 7. Portable Synthetic Fault Reproduction (FR-46)
Export a public-safe reproduction package (deterministic LCG synthetic ticks, SHA-256 checksummed, zero private market data):
```sh
python scripts/blackbox.py package \
  --out-dir results/pkg_timeout --events 200 --seed 42 \
  --fault-type unresponsive --fault-at-tick 5 --fault-delay-ms 120 --ipc-timeout-ms 20
```
Replay and verify deterministic fail-closed behavior (`UNKNOWN_OUTCOME`, `position_after: null`):
```sh
python scripts/blackbox.py replay results/pkg_timeout \
  --exe build/host/tradert --out-dir results/replay_timeout
```
- `replay` rejects tampered or schema-incompatible packages with exit code `2`.
- Output explicitly marks `"reproduction_scope": "SYNTHETIC_FAULT_REPRODUCTION"` and `"is_exact_historical_replay": false`, separating deterministic functional checks from nondeterministic latency observations.

---

## 8. Before / After Fix Validation (FR-47)
Compare multi-repetition before/after runs with strict workload parity, full reason-breakdown matching, optional `--dataset` SHA-256 verification, and optional row-by-row `--before-csv` / `--after-csv` decision-sequence hashing:
```sh
python scripts/blackbox.py validate-fix \
  --before results/qnx_p3/pi_fix_1.json results/qnx_p3/pi_fix_2.json results/qnx_p3/pi_fix_3.json results/qnx_p3/pi_fix_4.json results/qnx_p3/pi_fix_5.json \
  --after  results/qnx_p3/pi_inh_1.json results/qnx_p3/pi_inh_2.json results/qnx_p3/pi_inh_3.json results/qnx_p3/pi_inh_4.json results/qnx_p3/pi_inh_5.json \
  --output results/pi_fix_validation.json
```
Expected verdict: `FIX_VALIDATED` (`-63.87%` p99, `-99.43%` misses, `+271.26%` throughput). Any config, dataset checksum, or decision-sequence mismatch is rejected with `INVALID_COMPARISON`.

---

## 9. Configuration Advisor & Offline Dashboard (FR-39, FR-26)
Run the transparent rule-based advisor (no AI):
```sh
python scripts/advise_config.py results/evidence_package/host_benchmark_summary.json \
  --max-p99-us 100 --output results/advisor.json
```
Regenerate the standalone 13-section offline dashboard (zero external CDNs, historical quotes redacted):
```sh
python tools/report.py \
  --benchmark-json results/evidence_package/host_benchmark_summary.json \
  --blackbox-root results --redact-historical-quotes examples/qnx_dashboard.html
```

---

## 10. Authorized QNX Target Reproduction
Once runtime authorization is confirmed for your QNX SDP 8.0 target:
```sh
python scripts/reproduce.py --mode qnx --qnx-host root@127.0.0.1 --qnx-port 2222 \
  --out-dir results/qnx_reproduction
```
Never distribute QNX OS images, SDK binaries, credentials, or restricted broker market feeds (`data/private/`).

---

## 11. Troubleshooting
- **`Native QNX IPC is not available on this host`**: Expected on Windows/Linux — use `direct` mode on host or cross-compile with `q++ -V gcc_ntox86_64 -D_QNX_SOURCE` for QNX.
- **`package integrity check failed` (exit code 2)**: A file inside the incident package was modified or has an unsupported `schema_version`; regenerate via `scripts/blackbox.py package`.
- **`INVALID_COMPARISON` in `validate-fix`**: Before and after runs differ in risk limits, stress config, dataset SHA-256, or per-row decision sequence; rerun both sides with identical workload parameters.
- **High variance on QEMU TCG**: Expected under software emulation due to host OS preemption; always run ≥5 interleaved repetitions and report mean ± SD rather than single-run peaks.
