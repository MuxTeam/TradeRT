# TradeRT — Real-Time Order Path Benchmark for QNX 8.0

**MVP foundation v0.2.0 | Simulation only | Developer Tooling & Host Tools (proposed)**

TradeRT lets developers replay historical quotes, exercise deterministic order-risk rules and benchmark a QNX-native synchronous message-passing order path. A portable direct path provides a control, not a claim of superiority. No live brokerage, strategy profitability, exchange matching, or hard real-time guarantee.

## Quick start — portable host (C++17, CMake, Python 3)

Run `python scripts/verify_host.py` (or `python3` on Linux) for a complete build, unit tests, replay, independent risk audit, deterministic comparison and report. The report is written to `build/host/verification/report.html`. On Windows install CMake and Visual Studio C++ Build Tools or use WSL.

Manual equivalent (Linux/macOS):
```sh
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build --parallel
ctest --test-dir build --output-on-failure
python3 -m unittest discover -s tests -p 'test_*.py'
mkdir -p results
./build/tradert data/sample_ticks.csv results/events.csv direct 100 1000 synthetic
python3 tools/report.py results/events.csv results/report.html
```
Open `results/report.html` locally. Windows: use Visual Studio C++/CMake or WSL for host tests; multi-config generators place executables in `build/Release/`. QNX target is separate from WSL. The included sample is synthetic; the example report is an actual Linux host measurement, not QNX evidence.

## QNX 8.0 target — mandatory before submission
1. Obtain SDP 8.0 and a supported QEMU image from [QNX Everywhere](https://qnx.software/en/developers/get-started/qnx-everywhere). Follow the official [quickstart](https://qnx.com/developers/docs/8.0/com.qnx.doc.qnxtoolkit.user_guide/topic/quickstart_guide.html). Use a supported host/VM, not an assumed nested VM.
2. Source your installed `qnxsdp-env.sh` and run `q++ -V` to verify compiler variants. `bash scripts/build_qnx.sh gcc_ntox86_64` (or `gcc_ntoaarch64le` for AArch64; match actual target).
3. Using QNX Toolkit file transfer or configured SSH/SCP, copy both binaries and `data/sample_ticks.csv` to a writable target directory. On the **QNX target**:
```sh
uname -a
./engine_test
./tradert sample_ticks.csv native.csv native 1000 1000 synthetic
./tradert sample_ticks.csv direct.csv direct 1000 1000 synthetic
```
4. Copy CSVs to host and generate separate reports with `python3 tools/report.py native.csv native.html` and the equivalent for direct. Record target architecture, SDP version, actual clock, VM/CPU configuration, build commands, budget, repetitions and test output in `docs/QNX_EVIDENCE.md`. Do not present a cross-build alone as runtime evidence.
5. For historical replay, convert a permitted MT5 **tick** export (not candle OHLC):
```sh
python3 tools/import_mt5.py data/private/mt5_ticks.csv data/private/ticks.csv --scale 100 --limit 100000
```
Scale must match price precision and risk thresholds (see contract). Transfer normalized file to target, use `historical` source argument, and document provenance. Do not publish broker data without permission. No real historical data was supplied with this starter.

## CLI
`tradert input.csv output.csv [direct|native] [repeat=1] [budget_us=1000] [source=synthetic|historical]`
Replay is as-fast-as-possible, not wall-clock market timing. Each repeat resets position. Generated orders are deterministic test stimuli, not a trading strategy. Risk checks occur before simulated bid/ask fills. Latency is synchronous submit-to-result, excluding file I/O; budget misses are counted after the fact. Native path is compiled only on QNX and uses `ChannelCreate`, `ConnectAttach`, `MsgSend`, `MsgReceive`, `MsgReply` in a separate server thread. Host direct mode is explicitly not QNX. Native code is not yet cross-built or target-tested in this package.

## Team workflow
**Phase 0.2 first:** review the revised shared architecture and run the complete host gate on `feat/foundation-v2`. Do not create individual branches before user approval. See `docs/GITHUB_WORKFLOW.md` for remote bootstrap, PR policy and GitHub settings, and `docs/ARCHITECTURE.md` for module boundaries. Phase 1 splits into Person 1 (Core Engine, QNX, Market Data & Submission on `feat/core-data-qnx`) and Person 2 (Benchmark Runner, Verification & Dashboard on `feat/benchmark-dashboard`). Freeze v1 contracts. Merge small reviewed PRs; never force-push. See `docs/SUBMISSION.md` for final gates.

For equivalent target runs, use `python tools/verify_run.py native.csv --compare direct.csv` after copying the files to the host. This checks deterministic behavior, not QNX authenticity or relative speed.

## License
MIT for original source; team must verify rights before publishing all assets and data. QNX itself and SDK binaries are not included.
