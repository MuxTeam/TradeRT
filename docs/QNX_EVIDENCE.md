# QNX 8.0 Target Evidence & Person 2 Handoff — VERIFIED

> **Status**: **QNX SDP 8.0 cross-compilation and native x86_64 target execution VERIFIED** on `2026-12-13` under the accepted non-commercial QNX Everywhere license. All 13 controlled experiments (synthetic + 100,000-tick and 200,000-tick `US100.cash`, direct vs native IPC, idle vs CPU stress, default vs elevated `SCHED_RR` priority 15, paced/burst/crisis kill-switch, and risk profiles) passed 100% deterministic invariant audits on QNX 8.0.0.
>
> **Honest Disclosure**: QNX target runs executed in QEMU 11.1.0 software emulation (`-accel tcg -smp 2 -cpu max -m 1G`) inside a VMware Windows 10 VDS because nested KVM/WHPX is unavailable. Measurements reflect genuine QNX 8.0.0 microkernel IPC and scheduling behavior under QEMU TCG — **no hard-real-time guarantee is claimed from QEMU emulation**.

## 1. Verified Toolchain & Target Environment
- **Host Build Machine**: Windows 10 Pro (`10.0.19045`), VMware7,1 guest, AMD Ryzen 9 5950X (4 vCPUs), 8 GB RAM.
- **QNX SDP 8.0 Toolchain & Installed Packages** (`<HOST_USER_HOME>\qnx800`, non-commercial QNX Everywhere license verified at `%USERPROFILE%\.qnx\license\licenses`):
  - `com.qnx.qnx800`: `8.0.0.00141T202311271501L` (QNX SDP 8.0 Stable Build 141)
  - `com.qnx.qnx800.quickstart.qemu`: `0.5.0.00050T202609021847L` (QNX SDP 8.0 Quick Start Target Image for QEMU Build 50)
  - `q++ -V`: `12.2.0,gcc_ntox86_64 (default)`, `12.2.0,gcc_ntoaarch64le`
  - Cross-build command (exit code `0`, zero warnings):
    ```cmd
    call <HOST_USER_HOME>\qnx800\qnxsdp-env.bat
    q++ -V gcc_ntox86_64 -std=c++17 -O2 -Wall -Wextra -Iinclude src/engine.cpp src/transport.cpp src/stress.cpp src/main.cpp -o build/qnx/tradert
    q++ -V gcc_ntox86_64 -std=c++17 -O2 -Wall -Wextra -Iinclude src/engine.cpp src/transport.cpp src/stress.cpp tests/engine_test.cpp -o build/qnx/engine_test
    ```
- **QNX 8.0 Target Image**: Built from licensed local SDP 8.0 via `mkqnximage --type=qemu --arch=x86_64 --ssh-ident=... --noprompt` (stored outside repo in `<HOST_USER_HOME>\qnx-vm\output\`; never committed to Git).
- **QEMU Launch Command**:
  ```powershell
  qemu-system-x86_64.exe -accel tcg -smp 2 -cpu max -m 1G `
    -kernel <HOST_USER_HOME>\qnx-vm\output\ifs.bin `
    -drive file=<HOST_USER_HOME>\qnx-vm\output\disk-qemu,if=ide,format=raw,id=drv0 `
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

## 2B. Phase 2D — 4-Way 5× Interleaved Scheduling Matrix (2,000,000 Additional Events)
To resolve single-run ambiguity and isolate server vs client thread contention, all four scheduling configurations were executed **5 times each in interleaved order** (`def, srv, cli, both` × 5 = 20 runs) on 100,000 `US100.cash` ticks under identical 2-worker 80% CPU stress (`--stress-workers 2 --stress-intensity 80 --stress-duration-ms 30000`, 100% identical `FILLED=44,415` / `REJECTED=55,585` on every run):

| Config (5 Interleaved Reps) | Effective Sched (Client / Server) | p50 (µs) mean ± sd | p95 (µs) mean ± sd | p99 (µs) mean ± sd (min..max) | Max (µs) mean ± sd | Misses (>1000 µs) mean ± sd | Throughput (ops/s) | Stress Duration (ms) |
|---|---|---|---|---|---|---|---|---|
| Default (`m4_def_1..5`) | `rr:10` / `rr:10` | 11.81 ± 0.38 | 47.04 ± 6.90 | 693.46 ± 440.13 (190.7..1,069.5) | 8,494 ± 1,515 | 875.8 ± 186.4 (662..1,062) | 22,908 ± 4,428 | 4,495 ± 815 |
| Server-only (`m4_srv_1..5`) | `rr:10` / `rr:15` | 11.97 ± 0.50 | 46.48 ± 7.23 | 590.89 ± 477.41 (193.1..1,128.6) | 8,204 ± 1,559 | 888.6 ± 171.1 (728..1,087) | 22,754 ± 3,658 | 4,491 ± 733 |
| Client-only (`m4_cli_1..5`) | `rr:15` / `rr:10` | 11.39 ± 0.34 | 26.40 ± 1.99 | 71.34 ± 18.15 (54.5..102.2) | 3,411 ± 2,837 | 6.0 ± 5.8 (1..16) | 62,187 ± 5,547 | 1,623 ± 152 |
| Both (`m4_both_1..5`) | `rr:15` / `rr:15` | 11.36 ± 0.41 | 25.68 ± 2.73 | 70.67 ± 16.54 (53.1..95.1) | 1,961 ± 929 | 7.2 ± 8.6 (1..21) | 62,309 ± 6,363 | 1,623 ± 174 |

- **Technical Root Cause**: Elevating only the server thread (`--sched-scope server`) produced no statistically meaningful improvement over default (`888.6` vs `875.8` misses) because the synchronous client thread (`main` calling `MsgSend`) remained at priority `10` contending with the priority-10 stress workers on reply wakeup. Elevating the client thread (`--sched-scope client`) or both (`--sched-scope both`) triggers **QNX Neutrino `MsgSend` priority inheritance**, reducing `p99` ~9.8× (`693.5` → `70.7 µs`), misses >99% (`875.8` → `6.0–7.2`), and increasing throughput ~2.7× (`22.9k` → `62.3k ops/s`), while QEMU TCG still exhibits `1–3 ms` worst-case host-jitter spikes (no hard-RT claim).

## 2C. FR-28 — QNX Kernel Trace Analysis (`scripts/analyze_qnx_trace.py`)
Captured 1-second traces via `/system/bin/tracelogger` on instrumented kernel `procnto-smp-instr` (`TRACE_CPU_NUM:: 2`, `TRACE_CYCLES_PER_SEC:: 3394593808`), decoded via `traceprinter`, and parsed into machine-readable JSON summaries (`results/qnx_p2d/trace_def_summary.json`, `trace_both_summary.json`):
- **Default stressed (`trace_def`)**: `13,127` events over `1.266s`; `THREADY -> THRUNNING` dispatch delay (`2,308` pairs) `p50=41.5 µs`, `p99=6,317.8 µs`, `max=56,707.2 µs`; `KER_CALL:MSG_SENDV -> KER_EXIT:MSG_SENDV` (`320` pairs) `p99=12,276.2 µs`.
- **Both-elevated stressed (`trace_both`)**: `16,615` events over `1.265s`; `THREADY -> THRUNNING` (`2,785` pairs) `p50=39.2 µs`, `p99=5,900.3 µs`, `max=21,471.0 µs`; `MSG_SENDV` (`368` pairs) `p99=8,039.0 µs`.

## 2D. FR-29 — Separate-Process QNX Risk Service (`tradert_riskd` + `native-proc`)
- **Architecture**: Standalone QNX daemon `build/qnx/tradert_riskd` (`name_attach`) + fail-closed `NativeProc` client (`name_open`/`MsgSend`), preserving `direct` and `native` thread modes and frozen v1 CSV contract.
- **Equivalence**: `python tools/verify_run.py results/qnx_p2d/proc_100k.csv --compare results/qnx_verified/us100_direct.csv --meta results/qnx_p2d/proc_100k.json` -> **PASS (`100,000/100,000` identical events, `FILLED=44,415`, `REJECTED=55,585`)**.
- **Measured Cross-Process IPC Overhead**: `p50=71.10 µs`, `p95=156.30 µs`, `p99=280.61 µs`, `max=13,090.30 µs`, `misses=31`, `throughput=11,071 ops/s` (higher latency than in-process thread IPC `p50=20.8 µs` in exchange for OS process fault isolation).
- **Lifecycle & Fail-Closed**: Clean `SIGTERM` shutdown (`tradert_riskd STOPPED final_position=5`); subsequent `native-proc` client invocation failed closed with exit `1` and zero fills (`FR29_FAIL_CLOSED_PASS`).
- **Updated QNX Binary Checksums**:
  - `build/qnx/tradert`: `57bc35bcfe43b75b957d0f83dfd283548098618fdeff86fd579804a0c773cdd3`
  - `build/qnx/engine_test`: `29dc5ab8c7acd1bd579b783f1064faab6812e3aaddfd21be5444adcc9d03e20b`
  - `build/qnx/tradert_riskd`: `e2134ff34ef75c6fd601dcbdfadf014739207602f77eecbcacad0d06cacdb4ce`
  - `results/qnx_p2d/proc_100k.csv`: `be4010865d983fbbcb692ce58a49f37d3ab7305c704a3e99a7cedee80076e672`

## 2E. Phase 3 — QNX Priority Inversion Lab (FR-36), Watchdog (FR-34), Chaos & Timeout (FR-33/35), Universal Demo (FR-40)
- **FR-36 Controlled Priority Inversion (5× Interleaved on QNX 8.0.0, Client `rr:18`, Server `rr:10`, Competing Stress `rr:14` @ 2×90%, 100k `US100.cash` ticks)**:

| Channel Config (5 Interleaved Reps) | Server Prio During `MsgReceive` | p50 (µs) | p95 (µs) | p99 (µs) mean ± sd | Max (µs) mean ± sd | Misses (>1000 µs) mean ± sd | Throughput (ops/s) |
|---|---|---|---|---|---|---|---|
| Inheritance ENABLED (default) | `18..18` (inherited) | 10.97 ± 0.24 | 24.00 ± 0.94 | **54.80 ± 9.35** | **2,227 ± 977** | **3.8 ± 1.6** (`2..6`) | **66,042 ± 3,300** |
| Inheritance DISABLED (`_NTO_CHF_FIXED_PRIORITY`) | `10..10` (fixed) | 10.57 ± 0.25 | 40.89 ± 6.55 | 151.69 ± 17.16 | 21,995 ± 5,442 | 670.4 ± 57.4 (`581..719`) | 17,789 ± 3,273 |

  - Kernel traces decoded (`pi_inh_trace_summary.json`: `14,459` events, `2,555` `THREADY->THRUNNING` pairs, `364` `MSG_SENDV` pairs; `pi_fix_trace_summary.json`: `18,390` events, `3,110` `THREADY->THRUNNING` pairs, `427` `MSG_SENDV` pairs).
- **FR-34 Independent QNX Native Watchdog (`tradert_watchdog`)**: Monitored `tradert_riskd` via `ChannelCreate`/`SIGEV_PULSE_INIT`/`timer_create(CLOCK_MONOTONIC)`/`MsgReceivePulse`/`TimerTimeout`+`MsgSend` (`100 ms` interval, `50 ms` timeout, `max_misses=2`). After `kill -9` at `~1000 ms`, transitioned `STARTING (0 ms) -> HEALTHY (102 ms, rtt=441 µs) -> DEGRADED (1102 ms) -> HALTED_SAFE (1201 ms)` (`wd_fault.json`).
- **FR-33 & FR-35 Bounded `TimerTimeout` & Fail-Closed Protection**: On QNX native IPC (`--fault-type unresponsive --fault-at-tick 5 --fault-delay-ms 150 --ipc-timeout-ms 30`), `TimerTimeout` unblocked cleanly at `31 ms` (`ETIMEDOUT`), classified `UNKNOWN_OUTCOME`, preserved position (`20 -> 20`), refused retry, and halted fail-closed (`qnx_fault_timeout.json`).
- **FR-40 Domain-Neutral IPC Demo (`ipc_ping_demo --native`)**: `5,000` native QNX pings completed with `p50=17.121 µs`, `p99=106.337 µs`, `0` misses.

## 2F. Phase 3.1 Production Hardening & Person 2 Machine-Readable Output Contracts
All Phase 3.1 hardening changes were initially host-integration verified (`scripts/reproduce.py --mode host`) and QNX cross-compiled (`q++ -V gcc_ntox86_64`), and subsequently live-verified on QNX 8.0.0 x86_64 (see Live QNX 8.0.0 Final Runtime Verification below):
- **Watchdog Enforcement (`--latch-file`, `--watchdog-timeout-ms`)**: `tradert_watchdog` writes an atomic synced `HALTED_SAFE` latch and sends `KillSwitchOn`; `tradert_riskd` and `tradert` fail closed on latch presence or lost watchdog heartbeats, persisting across restarts until explicit authorized clear.
- **Durable Write-Ahead Journal (`--journal`, `--reconcile-pos`)**: Persists `INTENT` (synced via `fsync`/`_commit`) before execution, followed by `COMMIT`/`REJECT`/`UNCERTAIN`; startup recovery restores verified position & committed IDs (durable duplicate prevention across restarts) and fails closed on unresolved `INTENT`, `UNCERTAIN`, or CRC corruption unless explicitly reconciled.
- **Honest Unknown Execution Outcome (`--fault-out`)**: On `UNKNOWN_OUTCOME` (`TimerTimeout` / hang), emits `"position_after": null`, `"position_state": "UNKNOWN_SERVER_STATE"`, `"position_preserved": false`, `"halted_fail_closed": true`.
- **Machine-Readable Outputs for Person 2 (gitignored `results/`)**:
  - Priority inheritance: `results/qnx_p3/pi_inh_*.json`, `pi_fix_*.json`, `pi_inh_trace_summary.json`, `pi_fix_trace_summary.json`
  - Watchdog & fail-closed timeout: `results/qnx_p3/wd_fault.json`, `results/evidence_package/fault_unresponsive.json`, `results/evidence_package/latch_blocked.json`
  - Advisor & reproduction manifest: `results/p3_qnx_advisor.json`, `results/evidence_package/manifest.json`
  - Cross-process IPC & kernel traces: `results/qnx_p2d/proc_100k.json`, `results/qnx_p2d/trace_def_summary.json`, `results/qnx_p2d/trace_both_summary.json`

## 2G. Compliance & Licensing Audit
- **Git History Quote Audit**: Commit `141c83d` (`4ed2991` on `main`) committed `examples/qnx_dashboard.html` containing `3,311` downsampled raw `US100.cash` bid/ask entries (`26xxxxx`) prior to redaction in `bd34ded` (`0` entries). Shared history was **not** rewritten unilaterally; remediation requires either (a) coordinated `git filter-repo` history rewrite + force-push + GitHub cache purge, or (b) written broker redistribution confirmation.
- **QNX License Scope**: Local installation uses a non-commercial QNX Everywhere SDP 8.0 license (`%USERPROFILE%\.qnx\license\licenses`, `product-type 12`), which permits local development, evaluation, and non-commercial hackathon demonstration, and prohibits commercial deployment or redistribution of QNX SDK binaries or OS images (none are committed to Git).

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

## Live QNX 8.0.0 Final Runtime Verification (2026-12-14 — All 48/48 FRs Verified)
Executed on the activated QNX SDP 8.0 (`q++ 12.2.0,gcc_ntox86_64`) + QNX 8.0.0 x86_64 QEMU TCG target (`QNX noname 8.0.0 2026/10/30-09:10:05EDT x86pc x86_64`):
- **`./engine_test`**: `BlackBox record overhead: ~252–297 ns/event (dropped=17952)` | `Risk tests PASS`.
- **5× Interleaved Priority Inheritance with Full 10×100,000-Row Audit CSVs (`results/qnx_live_verify/pi/`, 2026-12-14 Newly Verified Experiment)**:
  - *Distinction from Historical Phase 3 Baseline*: Earlier Phase 3 runs (2026-12-13, JSON-only without retained CSVs) measured `670.4 → 3.8` misses (`-99.43%`) and `151.69 → 54.80 µs` p99 (`-63.87%`). The newly executed 2026-12-14 10-run suite below retains all 10 complete 100,000-row audit CSVs for full row-by-row decision-sequence verification.
  - Dataset SHA-256 (`us100_ticks.csv`): `969367536104c52ed3d9bf1d99164c3a83549fb70518ff7992422fc40299c88d` (`dataset_checksum_verified=true`).
  - Full row-by-row decision-sequence SHA-256 across all **1,000,000 audited rows**: `8cb1dafaabec02b816708df2b1ae1472e8b0694d4d55ffc05679cb582a15e0f6` (`decision_sequence_verified=true`, `44,415` fills / `55,585` rejects in every run; also matched by the 2 additional live-demo CSVs = `1,200,000` verified rows total).
  - Verdict **`FIX_VALIDATED`**: Deadline misses (`1000 µs`) **`844.6 ± 113.4` → `13.8 ± 9.1` (`-98.37%`)**, mean `p99` **`418.77 ± 194.47 µs` → `91.50 ± 18.48 µs` (`-78.15%`)**, mean `max` **`20,482.6 → 3,270.7 µs` (`-84.03%`)**, throughput **`14,022 → 51,711 ops/s` (`+268.79%`)**.
- **FR-34 (Live QNX Watchdog + Enforced Latch Halt)**: `tradert_watchdog` detected `kill -9 tradert_riskd` at `1203 ms`, wrote `HALTED_SAFE watchdog_halt_1203ms` to `/tmp/wd.latch`; subsequent `tradert --latch-file /tmp/wd.latch` halted fail-closed with **`events=0 filled=0 rejected=0 status=HALTED_FAIL_CLOSED`** (`affected_requests=16`, `position_after=0`).
- **FR-38 (Live QNX Durable Write-Ahead Journal Restart)**: Run 1 (`native`, `16` events) persisted `/tmp/qnx.journal` (`1,674` bytes, `11` fills); Run 2 restored position & durable dedup state (`2` fills, `14` rejected).
- **FR-43 & FR-48 (Live QNX `FlightRecorder` Capture)**: Verified in `tradert --blackbox-out` (`native`, `160` events) and domain-neutral `ipc_ping_demo --native --events 2000 --fault-at 100 --fault-delay-ms 10 --blackbox-out` (`p50=29.51 µs`, `p99=411.12 µs`, `3` misses).
- **FR-41 (Live Automated One-Command QNX Reproduction)**: `python scripts/reproduce.py --mode qnx --qnx-host 127.0.0.1 --qnx-port 2222` → **`QNX reproduction PASS -> manifest.json`** (cross-built 5 binaries, executed native suite + PI + timeout + watchdog latch on QNX, independently verified `qnx_native.csv` vs `qnx_direct.csv` + metadata).
- **Verbatim Terminal Transcript**: Stored locally in `results/qnx_live_verify/qnx_terminal_transcript.txt`.
