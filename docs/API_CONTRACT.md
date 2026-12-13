# Frozen Contract v1 & Phase 2 Backward-Compatible Extensions

## 1. Frozen v1 Input CSV (Unchanged)
`ts_ms,bid_ticks,ask_ticks` — UTF-8 without BOM, comma-separated integers, no quotes. Relative nonnegative milliseconds from first quote; nondecreasing timestamps; `0 < bid <= ask <= 1,000,000,000`; single instrument. `ticks` are exact integer price units (`scale = 10^digits`, e.g. `scale=100` for `0.01`). `tools/import_mt5.py` requires explicit `--scale`, carries forward last observed quotes once both exist, and rejects OHLC bars or non-integral scaled prices.

## 2. Frozen v1 Output CSV (Unchanged 16 Columns)
`platform,mode,source,run,order_id,ts_ms,side,qty,bid_ticks,ask_ticks,result,fill_ticks,position,latency_ns,budget_us,deadline_miss`

- `platform`: `QNX | Linux | Windows | Other`
- `mode`: `direct | native` (`native` permitted only on `QNX`)
- `source`: `synthetic | historical` (quotes provenance only; all fills are simulated)
- `run`: 1-based repeat index; `order_id`: 1..N monotonic; `side`: `BUY | SELL`; `qty`: `1..1,000,000`
- `result`: v1 reasons `FILLED | INVALID | SPREAD | QUANTITY | NOTIONAL | POSITION` + **Phase 2 proposed reason `KILL_SWITCH`** (emitted only when kill switch is activated)
- `fill_ticks`: `0` on any reject; `ask_ticks` on BUY fill, `bid_ticks` on SELL fill
- `position`: signed integer after decision; unchanged on any reject
- `latency_ns`: nonnegative `steady_clock` submission latency; `budget_us`: positive integer; `deadline_miss`: `0 | 1` (`latency_ns > budget_us * 1000`)

Existing v1 consumers (`tools/report.py`, `tools/verify_run.py`) remain 100% compatible for all runs that do not enable Phase 2 flags.

## 3. Risk Limits & Evaluation Priority
- **Frozen synthetic defaults**: `max_order=10`, `max_position=20`, `max_spread=10`, `max_notional=2,000,000` (price-units × qty).
- **Implemented CLI overrides (Phase 1, `f6c6827`)**:
  ```sh
  tradert <input.csv> <output.csv> [direct|native] [repeat=1..10000] [budget_us=1..1000000000] [synthetic|historical] \
      [--max-order N] [--max-position N] [--max-spread N] [--max-notional N]
  ```
- **Validated NASDAQ (`US100.cash`, `scale=100`) profile**: `--max-order 10 --max-position 20 --max-spread 200 --max-notional 13200000`.
- **Risk check priority**:
  - v1 (implemented): `INVALID -> SPREAD -> QUANTITY -> NOTIONAL -> POSITION -> FILLED`
  - Phase 2 (proposed with FR-19/20): `INVALID -> KILL_SWITCH -> SPREAD -> QUANTITY -> NOTIONAL -> POSITION -> FILLED`
  - Malformed orders remain `INVALID`; valid orders while kill switch is active deterministically reject as `KILL_SWITCH` (`fill_ticks=0`, position unchanged). Kill switch never closes positions or executes external trades.

## 4. Proposed Phase 2 Backward-Compatible CLI & Metadata Extensions (Planned — Coordinate Before Phase 2B)

All Phase 2 flags are **optional**; omitting them reproduces exact v1 behavior.

| Feature | Proposed Optional CLI Flags | Bounds / Rules |
|---|---|---|
| CPU Stress (FR-15) | `--stress-workers N` `--stress-intensity 1..100` `--stress-duration-ms N` | Default `0` workers (off). Bounded max workers & hard timeout; guaranteed join/cleanup on exit or error. |
| QNX Scheduling (FR-16) | `--sched-policy default\|fifo\|rr` `--sched-priority N` | Applied to QNX native server thread via `pthread_setschedparam`. Logs requested & effective policy/priority; explicit error/fallback on `EPERM`; starvation cap enforced. Non-QNX rejects or reports unsupported explicitly. |
| Replay & Burst (FR-17, FR-18, FR-30) | `--replay-mode fast\|paced\|burst\|crisis` `--replay-speed F` `--burst-rate N` `--burst-count N` `--burst-seed N` | Default `fast` (v1 as-fast-as-possible). `paced` follows `ts_ms` deltas; `burst`/`crisis` injects reproducible burst windows distinct from `repeat`. |
| Emergency Kill Switch (FR-19, FR-20) | `--kill-at-tick N` `--recover-at-tick N` | Deterministic tick-index activation & controlled recovery (`0 <= kill < recover` when both set); activation/recovery events logged to metadata. |
| Risk Profiles (FR-21) | `--risk-profile default\|nasdaq\|nasdaq-tight\|nasdaq-stress` | Convenience preset equivalent to explicit `--max-*` values; explicit `--max-*` overrides preset. |
| Run Metadata (FR-15..32) | `--meta-out path.json` | Optional JSON sidecar recording platform, `uname`, CLI args, active limits, stress config, requested/effective scheduling, kill-switch transitions, queue-delay summary, submit-latency summary, and wall-clock throughput. Keeps v1 16-column CSV untouched. |

### Independent Verifier (`tools/verify_run.py`) Coordination (FR-32)
Person 2 extends `tools/verify_run.py` with matching optional arguments (`--max-order`, `--max-position`, `--max-spread`, `--max-notional`, `--kill-at-tick`, `--recover-at-tick`, `--meta path.json`), defaulting to v1 limits (`10 / 20 / 10 / 2,000,000`, kill switch inactive).

## 5. Timing Scope & Separation of Metrics
- **Submission latency (`latency_ns`)**: `steady_clock` strictly around synchronous `Transport::submit(order)` (excludes CSV parsing, order construction, vector push, disk I/O).
- **Queue / pacing delay (Phase 2 paced/burst modes)**: Measured separately as `actual_submit_start - scheduled_arrival_time`; never mixed into `latency_ns`.
- **Wall-clock throughput**: `events / total_replay_wall_s`, reported in run metadata separately from per-order `latency_ns`.
- **Percentiles & Variability**: Nearest-rank `p50`, `p95`, `p99`, `max`, plus `mean`, standard deviation / IQR, and multi-budget SLA miss counts across **all rows** (no hidden warm-up deletion). No hard-real-time guarantee claimed from QEMU measurements.

## 6. Controlled Benchmark Experiment Matrix (8 Experiments)

All comparisons use equivalent datasets, builds, hardware/VM config, risk profiles, measurement scopes, and multiple measured repetitions.

| # | Experiment | Transport | CPU Load | Scheduling | Replay / Scenario |
|---|---|---|---|---|---|
| 1 | Idle Direct Control | QNX `direct` | Idle | Default | `fast` (`sample_ticks` & `us100_ticks`) |
| 2 | Idle Native IPC | QNX `native` | Idle | Default | `fast` (`sample_ticks` & `us100_ticks`) |
| 3 | Stressed Native (Default) | QNX `native` | Controlled stress (FR-15) | Default | `fast` (`us100_ticks`) |
| 4 | Stressed Native (Elevated) | QNX `native` | Equivalent stress (FR-15) | Elevated (`SCHED_FIFO`/`RR`, FR-16) | `fast` (`us100_ticks`) |
| 5 | Timestamp-Paced Replay | QNX `native` | Idle | Default | `paced` (`us100_ticks`, FR-17) |
| 6 | Controlled Market Burst | QNX `native` | Idle / Loaded | Default / Elevated | `burst` (FR-18) |
| 7 | Market Crisis + Kill Switch | QNX `native` | Controlled | Default | `crisis` + kill-switch activation & recovery (FR-19, FR-20, FR-30) |
| 8 | Risk Scenario Comparison | QNX `native` (and host control) | Idle | Default | Multi-profile (`default`, `nasdaq`, `nasdaq-tight`, `nasdaq-stress`, FR-21) |

## 7. QNX Target Handoff Contract
Person 1 provides Person 2 either (a) SSH/SCP access to the running QNX 8.0 x86_64 target with `tradert`, `engine_test`, and input CSVs, or (b) executes Person 2's reproducible command list on QNX and delivers unmodified `direct.csv`, `native.csv`, `--meta-out` JSON files, `uname -a`, and SHA-256 checksums.

## 8. Phase 4 BlackBox JSON Contracts & Person 2 Handoff (FR-43 – FR-48, Schema `1.0`)

### FlightRecorder Thread-Safety Contract (`include/blackbox.hpp`)
- `FlightRecorder` is a **single-producer, unsynchronized** circular recorder (`capacity` 8..65536, `post_window <= capacity/2`, zero heap allocations / zero disk I/O on `record()`, measured `~35 ns/event`).
- All `record()` and `trigger_incident()` calls must run on a single owning thread (or under external mutual exclusion). `snapshot()` and `export_json()` must only be called after recording quiesces.

### Machine-Readable JSON Outputs for Person 2 (`results/person2_handoff/`)
1. **`blackbox.json`** (`--blackbox-out`): `schema_version`, `application`, `platform`, `mode`, `clock_domain` (`std::chrono::steady_clock_relative_ns`), `thread_safety` (`single_producer_unsynchronized_hot_path`), `budget_us`, `capacity`, `post_window`, `total_recorded`, `stored_events`, `dropped_events`, `incident_triggered`, `frozen`, `trigger_seq`, `trigger_reason`, `events[]`.
2. **`incident_report.json`** (`blackbox.py diagnose`): `report_type: "blackbox_incident_diagnosis"`, `correlation` (`correlation_mode`, `clock_domains_synchronized: false`, `missing_signals[]`, `aligned_aggregate_metrics`, `uncertainty_notes[]`), `primary_rule_id`, `findings[]` (each with `rule_id`, `category`, `severity`, `confidence`, `summary`, `supporting_evidence`, `limitations[]`, `suggested_remediation`).
3. **`repro_spec.json`** (`blackbox.py package`): `package_type: "portable_incident_reproduction"`, `reproduction_scope: "SYNTHETIC_FAULT_REPRODUCTION"`, `is_exact_historical_replay: false`, `contains_private_market_data: false`, `workload` (`file`, `events`, `seed`, `sha256`), `fault_schedule`, `cli_args`, `deterministic_expectations`, `reproduction_command`.
4. **`replay_verification.json`** (`blackbox.py replay`): verifies schema/type/SHA-256 integrity (exit code `2` on tampered/incompatible packages), separates `deterministic_checks` from `nondeterministic_observations`, and preserves `reproduction_scope: "SYNTHETIC_FAULT_REPRODUCTION"` and `is_exact_historical_replay: false`.
5. **`fix_validation.json`** (`blackbox.py validate-fix`): checks `events_match`, `decisions_match`, `reason_breakdown_match`, `budget_match`, `platform_and_source_match`, `workload_config_match` (limits/stress/burst/kill-switch/replay), `dataset_checksum_match` (`--dataset` / `--dataset-sha256` or embedded `dataset_sha256`), and optional full row-by-row `decision_sequence_match` (`--before-csv` / `--after-csv`); emits `FIX_VALIDATED`, `FIX_REGRESSION`, `FIX_INCONCLUSIVE`, or `INVALID_COMPARISON` with multi-run mean ± stdev and limitations.

### Reproducible Commands for Person 2 (Public-Safe Synthetic & Existing QNX Aggregates)
```sh
python scripts/reproduce.py --mode host --out-dir results/evidence_package
python scripts/blackbox.py diagnose --app-meta results/qnx_p3/pi_fix_1.json --trace-json results/qnx_p3/pi_fix_trace_summary.json --output results/person2_handoff/reports/qnx_priority_inversion_diagnosis.json
python scripts/blackbox.py validate-fix --before results/qnx_p3/pi_fix_1.json results/qnx_p3/pi_fix_2.json results/qnx_p3/pi_fix_3.json results/qnx_p3/pi_fix_4.json results/qnx_p3/pi_fix_5.json --after results/qnx_p3/pi_inh_1.json results/qnx_p3/pi_inh_2.json results/qnx_p3/pi_inh_3.json results/qnx_p3/pi_inh_4.json results/qnx_p3/pi_inh_5.json --output results/person2_handoff/reports/qnx_pi_fix_validation.json
python scripts/blackbox.py package --out-dir results/person2_handoff/pkg_timeout --events 200 --seed 42 --fault-type unresponsive --fault-at-tick 5 --fault-delay-ms 120 --ipc-timeout-ms 20
python scripts/blackbox.py replay results/person2_handoff/pkg_timeout --exe build/host/tradert.exe --out-dir results/person2_handoff/replay_timeout
```
