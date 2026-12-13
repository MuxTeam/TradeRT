# Target Evidence & Person 2 Handoff — QNX PENDING

> **Status**: Host C++17 engine, risk tests, and Python tools are verified on Linux (WSL Ubuntu 24.04) and GitHub Actions (`ubuntu-latest`, `windows-latest`). **QNX SDP 8.0 cross-build and target execution remain PENDING** (deferred to final integration stage). Never present host results as QNX evidence.

## 1. Host & QEMU Environment Status
- **QEMU**: `qemu-system-x86_64` is pre-installed on both Windows (`C:\Program Files\qemu`) and WSL (`/usr/bin/qemu-system-x86_64`).
- **QNX SDP 8.0**: Not yet installed (`q++` and `QNX_TARGET` unavailable).

## 2. Exact QNX Build, Deployment & Execution Procedure (Final Integration)
1. **Install SDP 8.0 & QEMU Image** (manual myQNX / QNX Everywhere license):
   - Register/sign in at https://www.qnx.com/getqnx → install QNX Software Center (QSC) → activate license → install **QNX SDP 8.0** and **QNX SDP 8.0 Quick Start Target Image for QEMU (x86_64)**.
2. **Cross-build on host**:
   ```sh
   source ~/qnx800/qnxsdp-env.sh
   q++ -V
   bash scripts/build_qnx.sh gcc_ntox86_64
   ```
   Produces `build/qnx/tradert` and `build/qnx/engine_test`.
3. **Boot x86_64 QEMU target & transfer artifacts** (via QNX Toolkit or SSH/SCP to `<QNX_HOST>`):
   ```sh
   scp build/qnx/tradert build/qnx/engine_test data/sample_ticks.csv qnxuser@<QNX_HOST>:/tmp/tradert/
   ```
4. **Execute functional tests & smoke runs on QNX target**:
   ```sh
   uname -a
   cd /tmp/tradert
   ./engine_test
   ./tradert sample_ticks.csv native.csv native 1000 1000 synthetic
   ./tradert sample_ticks.csv direct.csv direct 1000 1000 synthetic
   ```
5. **Retrieve CSVs & verify equivalence on host**:
   ```sh
   scp qnxuser@<QNX_HOST>:/tmp/tradert/native.csv qnxuser@<QNX_HOST>:/tmp/tradert/direct.csv results/
   python3 tools/verify_run.py results/native.csv --compare results/direct.csv
   ```

## 3. Person 2 Handoff Package (Current Host Baseline)
Person 2 can develop and test `tools/benchmark.py`, `tools/verify_run.py`, and `tools/report.py` immediately without waiting for QNX:
- **Host build command**: `python3 scripts/verify_host.py` (produces `build/host/tradert`, `build/host/engine_test`, and verified CSVs in `build/host/verification/`).
- **Dataset**: `data/sample_ticks.csv` (16 synthetic ticks; frozen v1 header `ts_ms,bid_ticks,ask_ticks`).
- **CLI contract**: `tradert <input.csv> <output.csv> [direct|native] [repeat=1..10000] [budget_us=1..1000000000] [synthetic|historical]` (max 1M ticks, max 2M total events).
- **QNX handoff**: Once QNX SDP 8.0 is installed in final integration, Person 1 will deliver `build/qnx/tradert`, `uname -a`, SHA-256 checksums, and unmodified QNX `direct.csv` / `native.csv` outputs (or SSH access to the QEMU target).

## 4. Target Evidence Checklist (Fill Only After Real QNX Execution)
- [ ] SDP version and compiler variant (`q++ -V`):
- [ ] QNX target OS version (`uname -a`), architecture, VM hardware / CPU / RAM:
- [ ] Cross-build command and exit status:
- [ ] Target `engine_test` output:
- [ ] Native run command, CSV checksum, event count and results:
- [ ] Direct run on same target and identical workload:
- [ ] Dataset source/scale/permission; synthetic or historical explicitly stated:
- [ ] Report percentile values, budget and miss count:
- [ ] Video timestamp showing actual QNX native run:
