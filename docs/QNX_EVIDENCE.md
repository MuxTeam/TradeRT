# QNX 8.0 Target Evidence & Person 2 Handoff — VERIFIED

> **Status**: **QNX SDP 8.0 cross-compilation and native x86_64 target execution VERIFIED** on `2026-12-13` under the accepted non-commercial QNX Everywhere license. All 13 controlled experiments (synthetic + 100,000-tick and 200,000-tick `US100.cash`, direct vs native IPC, idle vs CPU stress, default vs elevated `SCHED_RR` priority 15, paced/burst/crisis kill-switch, and risk profiles) passed 100% deterministic invariant audits on QNX 8.0.0.
>
> **Honest Disclosure**: QNX target runs executed in QEMU 11.1.0 software emulation (`-accel tcg -smp 2 -cpu max -m 1G`) inside a VMware Windows 10 VDS because nested KVM/WHPX is unavailable. Measurements reflect genuine QNX 8.0.0 microkernel IPC and scheduling behavior under QEMU TCG — **no hard-real-time guarantee is claimed from QEMU emulation**.

## 1. Verified Toolchain & Target Environment
- **Host Build Machine**: Windows 10 Pro (`10.0.19045`), VMware7,1 guest, AMD Ryzen 9 5950X (4 vCPUs), 8 GB RAM.
- **QNX SDP 8.0 Toolchain & Installed Packages** (`C:\Users\Administrator\qnx800`, non-commercial QNX Everywhere license verified at `%USERPROFILE%\.qnx\license\licenses`):
  - `com.qnx.qnx800`: `8.0.0.00141T202311271501L` (QNX SDP 8.0 Stable Build 141)
  - `com.qnx.qnx800.quickstart.qemu`: `0.5.0.00050T202609021847L` (QNX SDP 8.0 Quick Start Target Image for QEMU Build 50)
  - `q++ -V`: `12.2.0,gcc_ntox86_64 (default)`, `12.2.0,gcc_ntoaarch64le`
  - Cross-build command (exit code `0`, zero warnings):
    ```cmd
    call C:\Users\Administrator\qnx800\qnxsdp-env.bat
    q++ -V gcc_ntox86_64 -std=c++17 -O2 -Wall -Wextra -Iinclude src/engine.cpp src/transport.cpp src/stress.cpp src/main.cpp -o build/qnx/tradert
    q++ -V gcc_ntox86_64 -std=c++17 -O2 -Wall -Wextra -Iinclude src/engine.cpp src/transport.cpp src/stress.cpp tests/engine_test.cpp -o build/qnx/engine_test
    ```
- **QNX 8.0 Target Image**: Built from licensed local SDP 8.0 via `mkqnximage --type=qemu --arch=x86_64 --ssh-ident=... --noprompt` (stored outside repo in `C:\Users\Administrator\qnx-vm\output\`; never committed to Git).
- **QEMU Launch Command**:
  ```powershell
  qemu-system-x86_64.exe -accel tcg -smp 2 -cpu max -m 1G `
    -kernel C:\Users\Administrator\qnx-vm\output\ifs.bin `
    -drive file=C:\Users\Administrator\qnx-vm\output\disk-qemu,if=ide,format=raw,id=drv0 `
    -netdev user,id=net0,hostfwd=tcp:127.0.0.1:2222-:22 -device virtio-net-pci,netdev=net0 -display none
  ```
- **Target `uname -a` & `pidin info`**:
  ```text
  QNX noname 8.0.0 2026/10/30-09:10:05EDT x86pc x86_64
  CPU:X86_64 Release:8.0.0  FreeMem:861MB/1023MB BootTime:Dec 13 12:10:34 UTC 2026
  Processes: 21, Threads: 113
  Processor1: 686 AMD 686 F6M6S3 3445MHz FPU
  Processor2: 686 AMD 686 F6M6S3 3445MHz FPU
  ```
- **Functional Test Suite on QNX (`./engine_test`)**: `Risk tests PASS` (exit `0`) — verified `direct` + `native` QNX IPC (`ChannelCreate`/`ConnectAttach(0,0,...)`/`MsgSend`/`MsgReceive`/`MsgReply`), default & NASDAQ limits, overflow bounds, emergency kill switch (`KILL_SWITCH`) & recovery over IPC, bounded `CpuStress` lifecycle, and `SCHED_RR` priority `15` verification via `pthread_setschedparam`/`pthread_getschedparam`.
- **Malformed Input Check on QNX**: Crossed-quote CSV rejected cleanly with non-zero exit.

## 2. Verified QNX 8.0.0 Experiment Matrix Results (`budget_us = 1000`)

All outputs stored unmodified in gitignored `results/qnx_verified/` (both `.csv` and `--meta-out` `.json`).

| Run File | Mode | Replay | Events | Filled | `KILL_SWITCH` | Misses (>1000 us) | Submit p50 (us) | Submit p95 (us) | Submit p99 (us) | Submit Max (us) | Wall Throughput (ops/s) | Effective Sched | Stress Workers / Iters | Queue Delay p99 (us) |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| `syn_direct` | `direct` | `fast` | 16,000 | 11,000 | 0 | 0 | 0.29 | 0.40 | 0.48 | 208.15 | 1,026,493 | `default:-1` | `0 / 0` | n/a (`fast`) |
| `syn_native` | `native` | `fast` | 16,000 | 11,000 | 0 | 0 | 20.75 | 63.16 | 141.07 | 875.55 | 11,095 | `rr:10` | `0 / 0` | n/a (`fast`) |
| `us100_direct` | `direct` | `fast` | 100,000 | 44,415 | 0 | 0 | 0.31 | 0.42 | 0.50 | 219.69 | 1,467,737 | `default:-1` | `0 / 0` | n/a (`fast`) |
| `us100_native` | `native` | `fast` | 100,000 | 44,415 | 0 | 30 | 20.81 | 64.36 | 161.17 | 96,676.17 | 29,305 | `rr:10` | `0 / 0` | n/a (`fast`) |
| `us100_native_stress_def` | `native` | `fast` | 100,000 | 44,415 | 0 | 1,097 | 12.62 | 59.41 | 1,225.16 | 24,355.99 | 17,142 | `rr:10` | `2 / 6,857,326` | n/a (`fast`) |
| `us100_native_stress_rr15` | `native` | `fast` | 100,000 | 44,415 | 0 | 722 | 11.86 | 41.63 | 277.52 | 8,139.85 | 26,368 | `rr:15` | `2 / 4,786,408` | n/a (`fast`) |
| `us100_paced_native` | `native` | `paced` | 100,000 | 44,415 | 0 | 0 | 18.65 | 47.06 | 90.39 | 983.51 | 39,750 | `rr:10` | `0 / 0` | 1,051,392.5 |
| `us100_burst_native` | `native` | `burst` | 100,000 | 44,415 | 0 | 10 | 19.48 | 53.75 | 118.36 | 9,467.67 | 36,053 | `rr:10` | `0 / 0` | 798,764.5 |
| `us100_crisis_direct` | `direct` | `crisis` | 100,000 | 23,867 | 30,000 | 0 | 0.32 | 0.48 | 0.92 | 180.59 | 50,722 | `default:-1` | `0 / 0` | 2,612.4 |
| `us100_crisis_native` | `native` | `crisis` | 100,000 | 23,867 | 30,000 | 5 | 20.93 | 54.14 | 120.60 | 18,221.65 | 35,634 | `rr:10` | `0 / 0` | 826,063.4 |
| `us100_tight_native` | `native` | `fast` | 100,000 | 24,464 | 0 | 0 | 18.01 | 48.56 | 101.35 | 857.16 | 41,259 | `rr:10` | `0 / 0` | n/a (`fast`) |
| `us100_stress_prof_native` | `native` | `fast` | 100,000 | 74,999 | 0 | 0 | 17.71 | 48.16 | 105.37 | 860.43 | 42,241 | `rr:10` | `0 / 0` | n/a (`fast`) |
| `us100_native_200k` | `native` | `fast` | 200,000 | 88,830 | 0 | 7 | 18.23 | 49.36 | 102.01 | 3,708.96 | 41,239 | `rr:10` | `0 / 0` | n/a (`fast`) |

### Key Verified Findings
- **100% Deterministic Equivalence (1,232,000 Audited Baseline Events across 13 Runs)**:
  - `python tools/verify_run.py results/qnx_verified/syn_native.csv --compare results/qnx_verified/syn_direct.csv` -> `Verified 16000 events / Equivalent workload and decisions: 16000 events`.
  - `python tools/benchmark.py analyze --input-dir results/qnx_verified --output results/p2c_qnx_audit.json` -> `13/13` verified (`32,000` synthetic + `1,000,000` across ten 100k `US100.cash` runs + `200,000` multi-repeat = **`1,232,000`** events), **7/7 verdicts PASS**.
  - Independent row-by-row audit verified 100% exact decision & position match across `us100_direct`, `us100_native`, `us100_native_stress_def`, `us100_native_stress_rr15`, `us100_paced_native`, and `us100_burst_native` (`FILLED=44,415`, `NOTIONAL=27,277`, `QUANTITY=11,312`, `SPREAD=9,512`, `POSITION=7,484`), matching the Windows host reference distribution exactly.
  - Crisis direct vs native (`--kill-at-tick 30000 --recover-at-tick 60000`): 100% identical (`FILLED=23,867`, `KILL_SWITCH=30,000`, zero position mutation during active kill switch, clean recovery at tick `60,000`).
  - 200,000-event `repeat=2` native run verified clean position reset across repeats (`FILLED=88,830`).

## 2B. Phase 2C — 5× Interleaved Repeated Priority Benchmark & Run-to-Run Variability (1,000,000 Additional Events)
To eliminate single-shot bias, Default (`rr:10`) and Elevated (`rr:15`) native IPC were executed **5 times each in interleaved order** (`def_1, rr15_1, ..., def_5, rr15_5`) on 100,000 `US100.cash` ticks under identical 2-worker 80% CPU stress (`--stress-workers 2 --stress-intensity 80 --stress-duration-ms 30000`):

| Config (5 Interleaved Reps) | Effective Sched | p50 (µs) mean ± sd | p95 (µs) mean ± sd | p99 (µs) mean ± sd (min..max) | Max (µs) mean ± sd | Misses (>1000 µs) mean ± sd (min..max) | Throughput (ops/s) mean ± sd | Stress Duration (ms) mean ± sd |
|---|---|---|---|---|---|---|---|---|
| Default (`rep_def_1..5`) | `rr:10` (`applied=False`) | 11.55 ± 0.27 | 39.69 ± 5.09 | 336.10 ± 362.56 (144.83..982.05) | 7,743.30 ± 1,142.77 | 741.00 ± 150.06 (615..980) | 26,465 ± 3,722 | 3,848 ± 591 (`5.22M` iters) |
| Elevated (`rep_rr15_1..5`) | `rr:15` (`applied=True`) | 11.85 ± 0.55 | 42.44 ± 5.46 | 631.20 ± 480.22 (166.88..1,265.86) | 18,907.66 ± 15,437.80 | 859.00 ± 197.09 (656..1,110) | 23,349 ± 4,480 | 4,409 ± 810 (`5.87M` iters) |

- **Honest Technical Finding**: While the initial single-shot run showed lower `p99` for `rr:15` (`277.52 µs` vs `1,225.16 µs`), **5 interleaved repetitions reveal substantial run-to-run overlap** with no consistent latency advantage under QEMU TCG. Two root causes explain this: (1) elevating only the server thread (`Native::serve` at `rr:15`) leaves the synchronous client thread (`main` calling `MsgSend`) at default priority `10` contending with the 2 stress workers on reply wakeup; (2) QEMU 11.1.0 software emulation (`-accel tcg`) inside a VMware guest introduces millisecond-scale host scheduling jitter (`max 6–43 ms`) that swamps single-tier priority differences. This reinforces why QEMU TCG must never be used to claim hard-real-time guarantees.

## 2C. Optional FR-28 — QNX Kernel Tracing Verification (`tracelogger` / `traceprinter`)
- **Capture**: `/system/bin/tracelogger -s 1 -f /tmp/tradert/qnx_trace.kev` executed concurrently with stressed `tradert` native IPC (`--sched-policy rr --sched-priority 15 --stress-workers 2 --stress-intensity 80`) on instrumented kernel `procnto-smp-instr` (`QNX 8.0.0`, `TRACE_CPU_NUM:: 2`, `TRACE_CYCLES_PER_SEC:: 3394593808`).
- **Decoded Output** (`traceprinter -f results/qnx_repeat5/qnx_trace.kev -o results/qnx_repeat5/qnx_trace.txt`, gitignored): `301,199`-byte trace decoded into **`18,273` kernel event lines**, confirming genuine QNX microkernel IPC and scheduler activity (`THREAD`: `8,386`, `THRUNNING`: `3,246`, `READY`: `2,713`, `REPLY`: `2,031`, `RECEIVE`: `1,748`, `SEND`: `1,553`, `INTR`: `1,415`).
- **FR-29 Assessment (Process Isolation)**: Explicitly **deferred** per Phase 2C guidance to avoid destabilizing the verified single-binary architecture and frozen contracts.

## 3. Person 2 Handoff Package & SHA-256 Checksums
All private/untracked handoff artifacts are ready locally (gitignored) for out-of-band transfer to Person 2:
- **Datasets**:
  - `data/sample_ticks.csv` (in repo, synthetic, 16 ticks): `847da841aeebd3cddb747ec34cfa74f3ee4c4fe7884d8937edfed54e6dfaf619`
  - `data/private/us100_ticks.csv` (private, `US100.cash` `FTMO-Demo`, `scale=100`, 100,000 ticks): `969367536104c52ed3d9bf1d99164c3a83549fb70518ff7992422fc40299c88d`
- **Executables**:
  - `build/qnx/tradert` (QNX 8.0 x86_64): `30b38e290b86d0eba176763708aa056feaa2886da04fc963b7da9500109dcb5b`
  - `build/qnx/engine_test` (QNX 8.0 x86_64): `0d8feba16e9075678d96cb8b91eb3f22d0ad1aa2ff99d641dbfc5455afd7e35b`
  - `build/host/tradert.exe` (Windows standalone static): `b517310c619fff76bb9eb01407d8660acf3360fe151722762b85d6004e089968`
  - `build/host/engine_test.exe` (Windows standalone static): `46563968cc3437239d46229505faee9db96f3eb958828a3b9a28b4d54ab8ddba`
- **Verified QNX Raw CSV & Metadata Outputs** (`results/qnx_verified/` — 13 `.csv` + 13 `.json` files):
  - `syn_native.csv`: `12571e29eca8e8343d86f0ee2fd73a5c0d66470b263f12bda9a7db0d8525dce2`
  - `syn_direct.csv`: `07670cd0fac1eefc591526a8502f83b7ffa3acdf3b27990a2d797020a3ef5c0e`
  - `us100_native.csv`: `8ef8a17a9d304930e1eaddd80f46086f67dc70f3588a14b01be47d216d561bff`
  - `us100_direct.csv`: `c533f13364774cd62853f1e2911d31a1291ed5d12460f793fcd38251bddb574c`
  - `us100_native_stress_def.csv`: `4a2fe68e7a0a63909128cce728184b3ee7636a029592adb9b97e16c00e8365b9`
  - `us100_native_stress_rr15.csv`: `5c7b169059d8f93b3c852d051a77d98964aab6d6c412f9cdad7eec9ad5526b09`
  - `us100_crisis_native.csv`: `fde90f13795c7830ac22472c69ca8122df9ab9f0c8c0be62633eb7d882e7f747`
  - `us100_native_200k.csv`: `877e5d23a267f2f5aea4c3b01b1110be35de7bb5059c2b3ea042f2483da84bce`

## 4. Target Evidence Checklist
- [x] SDP version and compiler variant (`q++ -V`): QNX SDP 8.0, `12.2.0,gcc_ntox86_64`
- [x] QNX target OS version (`uname -a`), architecture, VM hardware / CPU / RAM: `QNX noname 8.0.0 2026/10/30-09:10:05EDT x86pc x86_64`, QEMU 11.1.0 TCG, 2 vCPU, 1 GB RAM
- [x] Cross-build command and exit status: `q++ -V gcc_ntox86_64 ...` exit `0`
- [x] Target `engine_test` output: `Risk tests PASS` (exit `0`)
- [x] Native run command, CSV checksum, event count and results: Verified across 16k synthetic, 100k & 200k `US100.cash`, stress, priority, paced, burst, crisis, and risk profiles
- [x] Direct run on same target and identical workload: Verified (`syn_direct`, `us100_direct`, `us100_crisis_direct`) with 100% deterministic decision equivalence
- [x] Dataset source/scale/permission; synthetic or historical explicitly stated: `data/sample_ticks.csv` (synthetic) and `data/private/us100_ticks.csv` (`FTMO-Demo` `US100.cash`, `scale=100`, private/gitignored)
- [x] Report percentile values, budget and miss count: Recorded in Section 2 above and in `results/qnx_verified/*.json`
- [ ] Video timestamp showing actual QNX native run: Pending Person 2 demo video recording (`docs/SUBMISSION.md`)
