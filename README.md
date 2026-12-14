# TradeRT — Real-Time Order Path Benchmark & Financial Infrastructure Lab for QNX 8.0

**Feature Freeze Complete | 48/48 FRs Live-Verified on Host & QNX 8.0.0 x86_64 | Simulation Only**

TradeRT is a reusable real-time reliability, performance, failure-testing, and **BlackBox Incident Intelligence** laboratory for **QNX 8.0** (using financial order processing as its reference workload plus a domain-neutral `ipc_ping_demo`). It combines QNX-native synchronous microkernel IPC (`ChannelCreate`/`ConnectAttach`/`MsgSend`/`MsgReceive`/`MsgReply`), separate-process isolation (`tradert_riskd`), QNX native pulse/timer watchdogs (`tradert_watchdog`), `TimerTimeout` fail-closed protection, `_NTO_CHF_FIXED_PRIORITY` priority inheritance experiments, chaos fault injection, CRC32 write-ahead state journaling, a zero-allocation circular `FlightRecorder` (`include/blackbox.hpp`), evidence-based incident diagnosis, portable synthetic failure reproduction packages, before/after fix validation (`scripts/blackbox.py`), rule-based configuration advice, one-command reproduction (`python scripts/reproduce.py`), and a 13-section standalone offline financial-terminal dashboard.

No live brokerage, strategy profitability, AI, databases, cloud backend, exchange matching book, or hard-real-time guarantee from QEMU.

## Implementation Status
- **All 48 FRs Implemented (`FR-01`–`FR-48`)**:
  - **Phase 4 BlackBox Incident Intelligence (`FR-43`–`FR-48`, Feature Frozen)**: Header-only single-producer circular `FlightRecorder` (`include/blackbox.hpp`, measured ~35 ns/event, zero hot-path allocations), `scripts/blackbox.py` (`diagnose`, `package`, `replay` with strict schema/SHA-256 integrity rejection & `SYNTHETIC_FAULT_REPRODUCTION` scope, `validate-fix` with full workload config, dataset SHA-256 & row-by-row CSV decision-sequence hash checks), and non-financial integration in `examples/ipc_ping_demo.cpp`. The earlier QNX priority experiment produced (`FIX_VALIDATED`: `-63.87%` p99, `-99.43%` budget misses, `+271.26%` throughput across 5× runs). See [docs/API_CONTRACT.md](docs/API_CONTRACT.md) §8 for JSON schemas and Person 2 handoff commands.
  - **One-Command Public Reproduction (`FR-41`, `FR-42`)**: Run `python scripts/reproduce.py` (uses synthetic data only; zero private market data, credentials, or QNX binaries required) to build, test, run fault scenarios, advise configurations, render offline HTML, and write `results/evidence_package/manifest.json`.
  - **QNX 8.0.0 Native Verification**: `./engine_test` PASS, `ipc_ping_demo --native` (`5,000` pings, `p50=17.12 µs`, `p99=106.34 µs`, `0` misses), `tradert_watchdog` (`HALTED_SAFE` within ~200 ms after `kill -9`), `TimerTimeout` fail-closed (`31 ms` detection, `UNKNOWN_OUTCOME`), and the earlier 5× interleaved FR-36 priority inversion experiment (`3.8` misses with QNX priority inheritance vs `670.4` misses with `_NTO_CHF_FIXED_PRIORITY`). See [docs/QNX_EVIDENCE.md](docs/QNX_EVIDENCE.md).
  - **[Live QNX verification, 2026-12-14](docs/QNX_EVIDENCE.md#L153)** — QNX 8.0.0 x86_64 on QEMU TCG passed watchdog latch enforcement (FR-34), durable restart (FR-38), automated QNX reproduction (FR-41) and recorder capture in both applications (FR-43/48). The new five-pair experiment averaged 844.6 → 13.8 deadline misses with matching decision sequences across 1,000,000 audited rows. See the [three separate priority comparisons](docs/SUBMISSION.md#priority-inheritance-results).
- **Remaining External / Administrative Items**:
  1. **GitHub Support Purge of Read-Only PR Refs**: `refs/heads/main` (`4471928`) has `0` contaminated blobs, but read-only `refs/pull/6/head`–`refs/pull/14/head` remain on GitHub until purged via GitHub Support.
  2. **QEMU TCG Disclosure**: All QNX 8.0.0 measurements were captured under QEMU TCG software emulation (`-accel tcg`, 2 vCPU) using the activated QNX Everywhere non-commercial license and do not establish bare-metal hard-real-time bounds.

## Quick Start — Portable Host (C++17, CMake, Python 3)
Run `python scripts/verify_host.py` (or `python3` on Linux) for a complete build, C++ `ctest`, Python `unittest`, replay, independent risk audit, deterministic comparison, native-on-host refusal check, and offline HTML report (`build/host/verification/report.html`).

### Current CLI (v1 Frozen Positional Args + Optional Risk Overrides)
```sh
tradert input.csv output.csv [direct|native] [repeat=1] [budget_us=1000] [source=synthetic|historical] \
    [--max-order N] [--max-position N] [--max-spread N] [--max-notional N]
```
- Omitting `--max-*` uses frozen synthetic defaults (`10 / 20 / 10 / 2,000,000`).
- Validated NASDAQ (`US100.cash`, `scale=100`) profile: `--max-spread 200 --max-notional 13200000` (preserves exact `0.01` price precision without rounding).
- Replay is as-fast-as-possible by default; latency is synchronous `steady_clock` around `Transport::submit` excluding disk I/O. Native mode refuses non-QNX hosts.
- See [docs/API_CONTRACT.md](docs/API_CONTRACT.md) for proposed Phase 2 backward-compatible CLI extensions (`--stress-*`, `--sched-*`, `--replay-mode`, `--kill-at-tick`, `--recover-at-tick`, `--risk-profile`, `--meta-out`) and the 8-experiment benchmark matrix.

## QNX 8.0 Target — Mandatory Before Submission
1. Obtain QNX SDP 8.0 and the x86_64 QEMU Quick Start Target Image under the free non-commercial license at [QNX Everywhere](https://qnx.software/en/developers/get-started/qnx-everywhere).
2. Source `qnxsdp-env.sh`, verify `q++ -V`, and cross-build: `bash scripts/build_qnx.sh gcc_ntox86_64`.
3. Boot the x86_64 QEMU target (using software `-accel tcg` if hardware acceleration is unavailable), transfer `build/qnx/tradert`, `build/qnx/engine_test`, and input CSVs, run `uname -a`, `./engine_test`, and both `direct` and `native` workloads.
4. Retrieve unmodified CSVs and metadata, verify equivalence with `python tools/verify_run.py`, and record actual evidence in [docs/QNX_EVIDENCE.md](docs/QNX_EVIDENCE.md). Never present host measurements as QNX evidence.

## Team Workflow & Documentation
- **Current Phase — Phase 2A (`feat/competitive-foundation`)**: Planning & documentation freeze only; individual Phase 2 branches (`feat/p2-core-qnx` for Person 1 ~60%, `feat/p2-bench-dashboard` for Person 2 ~40%) start only after explicit approval.
- Key docs: [AGENTS.md](AGENTS.md) | [docs/QUICKSTART.md](docs/QUICKSTART.md) | [docs/CODELAB.md](docs/CODELAB.md) | [docs/FR_LIST.md](docs/FR_LIST.md) (48 FRs, frozen) | [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | [docs/API_CONTRACT.md](docs/API_CONTRACT.md) | [docs/ROADMAP.md](docs/ROADMAP.md) | [docs/GITHUB_WORKFLOW.md](docs/GITHUB_WORKFLOW.md) | [docs/QNX_EVIDENCE.md](docs/QNX_EVIDENCE.md) | [data/README.md](data/README.md).

## License & Compliance
MIT for original source. QNX SDP binaries, QNX OS images, credentials, and restricted broker market feeds (`data/private/`) are never distributed in Git and must comply with the accepted non-commercial QNX license and broker data terms.
