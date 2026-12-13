# TradeRT — Real-Time Order Path Benchmark & Financial Infrastructure Lab for QNX 8.0

**Phase 1 Host Baseline Merged (`dc4e5a7`) | Phase 2 Competitive Laboratory Planned | QNX 8.0 Target Pending | Simulation Only**

TradeRT replays synthetic and historical market quotes through a deterministic C++17 pre-trade risk engine to benchmark a QNX-native synchronous message-passing order path (`ChannelCreate`/`ConnectAttach`/`MsgSend`/`MsgReceive`/`MsgReply`) against a portable direct control path. Phase 2 extends TradeRT into a reproducible financial infrastructure testing laboratory covering controlled CPU stress, QNX real-time scheduling, paced/burst/crisis replay, emergency kill-switch controls, multi-budget SLA analysis, and an offline financial-terminal dashboard.

No live brokerage, strategy profitability, AI, databases, cloud backend, exchange matching book, or hard-real-time guarantee from QEMU.

## Implementation Status
- **Implemented & Host-Tested (Phase 1, `dc4e5a7`)**: C++17 integer risk engine (`FR-01`–`FR-07`, `FR-09`–`FR-12`, `FR-14`), QNX native IPC code with safe shutdown & layout `static_assert`s, configurable `--max-*` risk limits, standalone Windows MinGW build, 100,000 genuine `US100.cash` (`scale=100`, `FTMO-Demo`) ticks validated locally in gitignored `data/private/`, and passing Linux/Windows CI.
- **Pending / Blocked (P0)**: QNX SDP 8.0 cross-build and x86_64 QEMU target execution (`FR-08`, `FR-13`) awaiting manual myQNX authentication & non-commercial license activation (QEMU `11.1.0` installed on Windows VDS; software emulation `-accel tcg` ready).
- **Planned (Phase 2, `FR-15`–`FR-32`)**: Bounded CPU stress generator, QNX priority scheduling (`SCHED_FIFO`/`SCHED_RR`), timestamp-paced & burst/crisis replay, emergency kill switch & controlled recovery, risk scenario lab, 8-experiment benchmark matrix (`tools/benchmark.py`), 13-section offline financial-terminal dashboard, automatic PASS/FAIL verdicts, English QNX Codelab (`docs/CODELAB.md`), and optional P2 kernel tracing / separate-process risk service.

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
