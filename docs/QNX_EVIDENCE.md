# Target Evidence & Person 2 Handoff — QNX PENDING

> **Status**: Host C++17 engine, risk tests (default + NASDAQ custom limits), Python tools, and 100,000-tick real `US100.cash` host replay are verified on Windows VDS (MinGW-w64 GCC 16.2.0 + CMake 4.4.4 + Ninja 1.13.2) and previously on Linux WSL / GitHub Actions (`ubuntu-latest`, `windows-latest`). **QNX SDP 8.0 cross-build and target execution remain PENDING** (deferred to final integration stage). Never present host results as QNX evidence.

## 1. Host & Virtualization Environment Status (Windows VDS)
- **Host / VM**: Microsoft Windows 10 Pro (`10.0.19045`) running inside VMware (`VMware7,1`), AMD Ryzen 9 5950X (4 vCPUs), 8 GB RAM, ~26 GB free on `C:\`.
- **Virtualization Capabilities**:
  - `Win32_Processor.VirtualizationFirmwareEnabled`: `True`
  - `Win32_ComputerSystem.HypervisorPresent`: `True` (guest VM under VMware hypervisor)
  - `VirtualMachinePlatform`: `Enabled`, `Microsoft-Windows-Subsystem-Linux`: `Enabled`
  - `Microsoft-Hyper-V-All`: `Disabled`, `HypervisorPlatform` (WHPX): `Disabled`
  - **QEMU**: Not installed on this VDS (`qemu-system-x86_64` absent).
  - **QNX Deployment Note**: Because this VDS is a VMware guest with WHPX/Hyper-V disabled, verify whether nested virtualization / WHPX or WSL2 KVM is exposed before attempting accelerated QEMU; otherwise run QNX 8.0 x86_64 QEMU via software emulation (TCG) or on a supported bare-metal/non-nested host as required by QNX Quickstart.
- **QNX SDP 8.0**: Deferred until final integration (`q++` and `QNX_TARGET` not yet installed).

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
   scp build/qnx/tradert build/qnx/engine_test data/sample_ticks.csv data/private/us100_ticks.csv qnxuser@<QNX_HOST>:/tmp/tradert/
   ```
4. **Execute functional tests & smoke/historical runs on QNX target**:
   ```sh
   uname -a
   cd /tmp/tradert
   ./engine_test
   ./tradert sample_ticks.csv native.csv native 1000 1000 synthetic
   ./tradert sample_ticks.csv direct.csv direct 1000 1000 synthetic
   ./tradert us100_ticks.csv us100_native.csv native 1 1000 historical --max-spread 200 --max-notional 13200000
   ./tradert us100_ticks.csv us100_direct.csv direct 1 1000 historical --max-spread 200 --max-notional 13200000
   ```
5. **Retrieve CSVs & verify equivalence on host**:
   ```sh
   scp qnxuser@<QNX_HOST>:/tmp/tradert/native.csv qnxuser@<QNX_HOST>:/tmp/tradert/direct.csv results/
   python3 tools/verify_run.py results/native.csv --compare results/direct.csv
   ```

## 3. Person 2 Handoff Package (Verified Host Baseline + Real NASDAQ Dataset)
Person 2 can develop and test `tools/benchmark.py`, `tools/verify_run.py`, and `tools/report.py` immediately against both synthetic and real historical workloads without waiting for QNX:
- **Host build & gate**: `python scripts/verify_host.py` (produces standalone statically-linked MinGW binaries on Windows: `build/host/tradert.exe` and `build/host/engine_test.exe`, plus verified CSVs and HTML report in `build/host/verification/`).
- **Frozen v1 CLI + Backward-Compatible Limit Overrides**:
  ```sh
  tradert <input.csv> <output.csv> [direct|native] [repeat=1..10000] [budget_us=1..1000000000] [synthetic|historical] [--max-order N] [--max-position N] [--max-spread N] [--max-notional N]
  ```
  - Omitting `--max-*` keeps the exact frozen defaults (`max_order=10`, `max_position=20`, `max_spread=10`, `max_notional=2,000,000`).
  - Output CSV v1 columns, reason names, units, and `tools/report.py` compatibility are unchanged.
- **Datasets & Verified Checksums**:
  - **Synthetic (in repo)**: `data/sample_ticks.csv` — 16 ticks, SHA-256 `847da841aeebd3cddb747ec34cfa74f3ee4c4fe7884d8937edfed54e6dfaf619`.
  - **Real Historical NASDAQ (out-of-band in gitignored `data/private/`)**: `data/private/us100_ticks.csv` — 100,000 genuine `US100.cash` (`FTMO-Demo`, `digits=2`, `--scale 100`, UTC `2026-12-11T19:43:37.211Z`–`23:49:59.480Z`), SHA-256 `969367536104c52ed3d9bf1d99164c3a83549fb70518ff7992422fc40299c88d`.
  - **Host Windows Standalone Executables** (`build/host/`, gitignored, rebuildable via `python scripts/verify_host.py`):
    - `tradert.exe` SHA-256: `15cb0c47ffa16d7b5939846492e8eb7941f9989e9aefa605ffac31ee52187a58`
    - `engine_test.exe` SHA-256: `f80884fb369b252bd3e0a879300fce90af193e0c307a67bb62b73a33c7bdabf4`
- **Validated Real-Data Host Replay (Windows `direct` control — NOT QNX evidence)**:
  - Command: `tradert data/private/us100_ticks.csv results/us100_nasdaq_run1.csv direct 1 1000 historical --max-spread 200 --max-notional 13200000`
  - Outcomes across 100,000 events (100% deterministic across repeated runs and `repeat=2` 200,000-event position-reset check): `FILLED=44415`, `NOTIONAL=27277`, `QUANTITY=11312`, `SPREAD=9512`, `POSITION=7484`; `budget_misses=0` (budget `1000 us`), `tools/report.py` renders cleanly.
  - **Person 2 Action Item**: Add matching optional `--max-order`, `--max-position`, `--max-spread`, `--max-notional` arguments to `tools/verify_run.py` and `tools/benchmark.py` (defaulting to `10/20/10/2000000`) so `verify_run.py` can audit both synthetic default runs and custom-limit historical runs.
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
