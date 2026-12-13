# TradeRT — Real-Time Order Path Benchmark & Financial Infrastructure Lab for QNX 8.0

**Phase 2D Complete & QNX 8.0.0 Verified | 32/32 FRs Implemented & Verified | Simulation Only**

TradeRT replays synthetic and historical market quotes through a deterministic C++17 pre-trade risk engine to benchmark a QNX-native synchronous message-passing order path (`ChannelCreate`/`ConnectAttach`/`MsgSend`/`MsgReceive`/`MsgReply`) and optional separate-process QNX risk service (`tradert_riskd` via `name_attach`/`name_open`) against a portable direct control path. It includes bounded CPU stress generation, 4-way QNX real-time scheduling experiments (`--sched-scope server|client|both`), paced/burst/crisis replay, emergency kill-switch & recovery controls, multi-budget SLA analysis, an independent audit verifier, a 13-section standalone offline financial-terminal dashboard, QNX kernel trace analysis (`scripts/analyze_qnx_trace.py`), and an English QNX Codelab.

No live brokerage, strategy profitability, AI, databases, cloud backend, exchange matching book, or hard-real-time guarantee from QEMU.

## Implementation Status
- **All 32 FRs Implemented & Verified on Host + QNX 8.0.0 x86_64 (`FR-01`–`FR-32`)**:
  - Core C++17 integer risk engine, QNX native thread IPC (`native`), separate-process QNX risk service (`tradert_riskd` + fail-closed `native-proc`, `FR-29`), bounded CPU stress (`FR-15`), QNX `SCHED_FIFO`/`SCHED_RR` scheduling with `--sched-scope server|client|both` (`FR-16`), paced/burst/crisis replay (`FR-17`, `FR-18`, `FR-30`), emergency kill switch & recovery (`FR-19`, `FR-20`), risk profiles (`FR-21`), and `--meta-out` JSON.
  - Verified on licensed **QNX SDP 8.0 Stable Build 141** (`q++ 12.2.0,gcc_ntox86_64`) and **QNX 8.0.0 x86_64** under QEMU 11.1.0 TCG: `./engine_test` PASS, 13 baseline runs (`1,232,000` audited events, 7/7 verdicts PASS), 4-way 5× interleaved priority matrix (`2,000,000` events demonstrating QNX `MsgSend` priority inheritance), FR-29 separate-process equivalence + fail-closed test, and FR-28 `tracelogger` JSON summaries (`scripts/analyze_qnx_trace.py`). See [docs/QNX_EVIDENCE.md](docs/QNX_EVIDENCE.md).
  - Python stdlib benchmark suite (`tools/benchmark.py`), independent verifier (`tools/verify_run.py`), 13-section offline dashboard (`tools/report.py`, redacted public artifact [examples/qnx_dashboard.html](examples/qnx_dashboard.html)), and English QNX Codelab ([docs/CODELAB.md](docs/CODELAB.md)).
- **Remaining Before Submission**: Demo video recording (<3 min) and Devpost upload (Person 2, [docs/SUBMISSION.md](docs/SUBMISSION.md)).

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
- Key docs: [AGENTS.md](AGENTS.md) | [docs/FR_LIST.md](docs/FR_LIST.md) (32 FRs) | [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | [docs/API_CONTRACT.md](docs/API_CONTRACT.md) | [docs/ROADMAP.md](docs/ROADMAP.md) | [docs/GITHUB_WORKFLOW.md](docs/GITHUB_WORKFLOW.md) | [docs/QNX_EVIDENCE.md](docs/QNX_EVIDENCE.md) | [docs/SUBMISSION.md](docs/SUBMISSION.md) | [data/README.md](data/README.md).

## License & Compliance
MIT for original source. QNX SDP binaries, QNX OS images, credentials, and restricted broker market feeds (`data/private/`) are never distributed in Git and must comply with the accepted non-commercial QNX license and broker data terms.
