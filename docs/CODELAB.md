# TradeRT QNX 8.0 Codelab — Real-Time Order Path & Risk Control Lab (FR-31)

This hands-on tutorial guides developers through building, cross-compiling, running, and benchmarking **TradeRT** on **QNX Software Development Platform (SDP) 8.0**. Every command and measurement below is reproduced directly from the verified TradeRT codebase and QNX 8.0.0 x86_64 execution.

> **Scope & Honest Disclosure**: TradeRT is a deterministic simulation and benchmarking tool (no live trading, no profitability claims). The target measurements shown below were executed on **QNX 8.0.0 x86_64** under **QEMU 11.1.0 software emulation (`-accel tcg`)**, which demonstrates genuine QNX microkernel IPC and priority scheduling behavior without claiming hard-real-time guarantees from QEMU.

---

## 1. Prerequisites & QNX SDP 8.0 Setup
1. Register for a free non-commercial **QNX Everywhere** license at [qnx.com/getqnx](https://www.qnx.com/getqnx) and install **QNX SDP 8.0** via QNX Software Center (e.g. `C:\Users\Administrator\qnx800` on Windows or `~/qnx800` on Linux).
2. Install **QEMU** (`qemu-system-x86_64`), **CMake**, a host C++17 compiler, and **Python 3**.
3. Initialize the SDP 8.0 environment and verify compiler variants:
   ```cmd
   call C:\Users\Administrator\qnx800\qnxsdp-env.bat
   q++ -V
   ```
   Expected output includes `12.2.0,gcc_ntox86_64 (default)`.
4. Build a local x86_64 QEMU target image (outside the Git repository) with SSH key login:
   ```cmd
   ssh-keygen -q -t ed25519 -N "" -f %USERPROFILE%\.ssh\id_ed25519
   mkdir %USERPROFILE%\qnx-vm && cd /d %USERPROFILE%\qnx-vm
   mkqnximage --type=qemu --arch=x86_64 --ssh-ident=C:/Users/Administrator/.ssh/id_ed25519.pub --noprompt
   ```

---

## 2. TradeRT Architecture & QNX Native IPC
TradeRT separates quote ingestion, replay/stress control, transport, and deterministic pre-trade risk checks:
- **Risk Engine** (`include/engine.hpp`, `src/engine.cpp`): Bounded integer price math (`0 < bid <= ask <= 10^9`, `qty <= 10^6`, zero dynamic allocation or disk I/O inside `process()`). Rejection priority: `INVALID -> KILL_SWITCH -> SPREAD -> QUANTITY -> NOTIONAL -> POSITION -> FILLED`.
- **Native QNX IPC Transport** (`src/transport.cpp`, compiled under `#ifdef __QNXNTO__`):
  - Server thread creates a kernel channel with `ChannelCreate(0)` and attaches via `ConnectAttach(0, 0, chid_, _NTO_SIDE_CHANNEL, 0)`.
  - Client submits trivially copyable `Request{Cmd, Order}` structs synchronously via `MsgSend(coid_, &req, sizeof(req), &r, sizeof(r))`.
  - Server loops on `MsgReceive` → `engine_.process()` (or `KillSwitchOn`/`KillSwitchOff`/`Shutdown`) → `MsgReply`.
  - Optional QNX scheduling (`FR-16`) configures the server thread via `pthread_setschedparam(SCHED_FIFO|SCHED_RR, priority)` (bounded `1..31` to avoid starving critical system threads) and verifies effective scheduling via `pthread_getschedparam`.
- **Bounded CPU Stress Generator** (`src/stress.cpp`, `FR-15`): RAII duty-cycled worker threads with hard auto-stop duration (`1..60000 ms`) and deterministic cleanup.

---

## 3. Cross-Compilation for QNX 8.0 x86_64
From the TradeRT repository root (with `qnxsdp-env` active):
```cmd
mkdir build\qnx
q++ -V gcc_ntox86_64 -std=c++17 -O2 -Wall -Wextra -Iinclude src/engine.cpp src/transport.cpp src/stress.cpp src/main.cpp -o build/qnx/tradert
q++ -V gcc_ntox86_64 -std=c++17 -O2 -Wall -Wextra -Iinclude src/engine.cpp src/transport.cpp src/stress.cpp tests/engine_test.cpp -o build/qnx/engine_test
```
*(On Linux/macOS hosts, run `source ~/qnx800/qnxsdp-env.sh && bash scripts/build_qnx.sh gcc_ntox86_64`.)*

---

## 4. Boot QNX 8.0 Target & Transfer Artifacts
Launch the QNX 8.0 x86_64 image in QEMU (software emulation `-accel tcg`, 2 vCPUs, 1 GB RAM, SSH forwarded on `127.0.0.1:2222`):
```powershell
qemu-system-x86_64.exe -accel tcg -smp 2 -cpu max -m 1G `
  -kernel C:\Users\Administrator\qnx-vm\output\ifs.bin `
  -drive file=C:\Users\Administrator\qnx-vm\output\disk-qemu,if=ide,format=raw,id=drv0 `
  -netdev user,id=net0,hostfwd=tcp:127.0.0.1:2222-:22 -device virtio-net-pci,netdev=net0 -display none
```
Verify the QNX kernel and transfer binaries plus datasets:
```powershell
$opts = @("-o","StrictHostKeyChecking=no","-o","Ciphers=aes128-ctr","-o","MACs=hmac-sha2-256","-i","$env:USERPROFILE\.ssh\id_ed25519")
ssh @opts -p 2222 root@127.0.0.1 "uname -a; mkdir -p /tmp/tradert"
scp @opts -P 2222 build/qnx/tradert build/qnx/engine_test data/sample_ticks.csv root@127.0.0.1:/tmp/tradert/
```
*(If you have normalized historical NASDAQ ticks in `data/private/us100_ticks.csv`, transfer them to `/tmp/tradert/` as well.)*

---

## 5. Run Functional Risk, IPC & Scheduling Tests on QNX
```sh
cd /tmp/tradert
chmod +x tradert engine_test
./engine_test
```
Expected output: `Risk tests PASS` (verifies `direct` and `native` QNX IPC, default and NASDAQ limits, overflow bounds, `KILL_SWITCH` activation/recovery over IPC, bounded `CpuStress`, and QNX `SCHED_RR` priority 15).

---

## 6. Reproduce QNX Benchmark & Crisis Experiments
Run the synthetic baseline (`16,000` events) and 100,000-tick `US100.cash` (`--risk-profile nasdaq`) experiments on the QNX target:
```sh
# 1. Synthetic Direct vs Native IPC
./tradert sample_ticks.csv syn_direct.csv direct 1000 1000 synthetic --meta-out syn_direct.json
./tradert sample_ticks.csv syn_native.csv native 1000 1000 synthetic --meta-out syn_native.json

# 2. Idle 100k NASDAQ Direct vs Native IPC
./tradert us100_ticks.csv us100_direct.csv direct 1 1000 historical --risk-profile nasdaq --meta-out us100_direct.json
./tradert us100_ticks.csv us100_native.csv native 1 1000 historical --risk-profile nasdaq --meta-out us100_native.json

# 3. CPU Stress (2 workers @ 80%): Default (rr:10) vs Elevated QNX Scheduling (rr:15)
./tradert us100_ticks.csv us100_native_stress_def.csv native 1 1000 historical --risk-profile nasdaq --stress-workers 2 --stress-intensity 80 --stress-duration-ms 30000 --meta-out us100_native_stress_def.json
./tradert us100_ticks.csv us100_native_stress_rr15.csv native 1 1000 historical --risk-profile nasdaq --stress-workers 2 --stress-intensity 80 --stress-duration-ms 30000 --sched-policy rr --sched-priority 15 --meta-out us100_native_stress_rr15.json

# 4. Market Crisis + Emergency Kill Switch (tick 30,000) & Controlled Recovery (tick 60,000)
./tradert us100_ticks.csv us100_crisis_native.csv native 1 1000 historical --risk-profile nasdaq --replay-mode crisis --burst-rate 200000 --burst-count 2000 --kill-at-tick 30000 --recover-at-tick 60000 --meta-out us100_crisis_native.json
```

### Reference Verified QNX 8.0.0 Measurements (QEMU 11.1.0 TCG, 2 vCPU)
- **Idle 100k NASDAQ**: `direct` `p99 = 0.50 µs` (`0` misses) vs `native` `p99 = 161.17 µs` (`30` misses > `1000 µs`); identical risk decisions (`44,415` fills, `55,585` rejects).
- **4-Way 5× Interleaved Stressed 100k NASDAQ (2×80% CPU stress)**:
  - Default (`cli rr:10, srv rr:10`): `p99 = 693.46 ± 440.13 µs`, `875.8 ± 186.4` misses, `22,908 ops/s`.
  - Server-only (`--sched-scope server`, `cli rr:10, srv rr:15`): `p99 = 590.89 ± 477.41 µs`, `888.6 ± 171.1` misses (client thread still contends at priority 10).
  - Client-only (`--sched-scope client`, `cli rr:15, srv rr:10`): `p99 = 71.34 ± 18.15 µs`, `6.0 ± 5.8` misses, `62,187 ops/s` (QNX `MsgSend` priority inheritance).
  - Both (`--sched-scope both`, `cli rr:15, srv rr:15`): `p99 = 70.67 ± 16.54 µs`, `7.2 ± 8.6` misses, `62,309 ops/s`.
- **Separate-Process Risk Service (`tradert_riskd` + `native-proc`, FR-29)**: `100,000/100,000` identical decisions, `p50 = 71.10 µs`, `p99 = 280.61 µs`, `31` misses, fail-closed when service stops.
- **Crisis + Kill Switch**: `30,000` consecutive `KILL_SWITCH` rejects with zero position mutation, followed by clean recovery at tick `60,000` (`23,867` total fills; 100% identical between `direct` and `native`).

---

## 7. Independent Audit & Offline Dashboard Generation
Copy the unmodified `.csv` and `.json` files to `results/qnx_verified/` on your host, then run:
```sh
# Independent single-pair equivalence check
python tools/verify_run.py results/qnx_verified/syn_native.csv --compare results/qnx_verified/syn_direct.csv --meta results/qnx_verified/syn_native.json

# Full multi-experiment statistical analysis, multi-budget SLA (50..1000 us), and PASS/FAIL verdicts
python tools/benchmark.py analyze --input-dir results/qnx_verified --output results/qnx_benchmark_summary.json

# Generate standalone 13-section offline financial-terminal dashboard
python tools/report.py --benchmark-json results/qnx_benchmark_summary.json examples/qnx_dashboard.html
```
Open `examples/qnx_dashboard.html` directly in any browser without internet access.

---

## 8. Interpreting the Dashboard
- **Direct vs Native IPC**: Direct mode measures in-process function call overhead (control); native mode includes QNX kernel `MsgSend`/`MsgReceive`/`MsgReply` context switch and scheduling.
- **Submit Latency vs Queue Delay vs Throughput**: Submission latency strictly brackets `Transport::submit()`; queue/pacing delay is reported separately only in `paced`/`burst`/`crisis` modes; wall-clock throughput covers the full replay loop.
- **Verdicts**: Automatically compare measured values against explicit configured targets without altering raw measurements.
