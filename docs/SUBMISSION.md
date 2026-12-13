# Final Delivery Checklist, Presentation & Devpost Submission

Official site: https://qnx.devpost.com/ | Rules: https://qnx.devpost.com/rules | Deadline: 2026-12-15 14:00 EST (22:00 Turkey time). Proposed category: **Developer Tooling & Host Tools** (plus **Codelab / Tutorial** prize via `docs/CODELAB.md` where eligible).

## Delivery Checklist
- [x] Public MIT repository with clean source, build/run instructions, and zero secrets, QNX binaries, or restricted broker data in Git.
- [x] QNX 8.0.0 x86_64 target proof (`uname -a`, `./engine_test`, 13 controlled `direct`/`native` runs, SHA-256 checksums) recorded in [docs/QNX_EVIDENCE.md](QNX_EVIDENCE.md).
- [x] Real historical NASDAQ (`US100.cash`, `scale=100`, 100,000 ticks) validated locally in gitignored `data/private/`; synthetic vs historical data explicitly labeled everywhere.
- [x] 13-section standalone offline financial-terminal dashboard generated directly from verified QNX 8.0.0 outputs (`examples/qnx_dashboard.html`).
- [x] Reproducible English QNX Codelab published in [docs/CODELAB.md](CODELAB.md).
- [ ] Both team members confirmed on Devpost submission.
- [ ] Public YouTube demo video (<3 minutes, no unlicensed music or third-party marks) recorded and linked.
- [ ] Devpost project text, screenshots, repo URL, Codelab link, and video URL submitted before deadline.

### Open Compliance Blockers (Require Explicit Maintainer Action Before Public Finalization)
1. **Historical Market Data in Earlier Git History (`141c83d`)**: Commit `141c83d` (merged via `4ed2991`) committed `examples/qnx_dashboard.html` containing `3,311` downsampled `US100.cash` (`FTMO-Demo`) bid/ask price entries. Current `examples/qnx_dashboard.html` is redacted (`0` raw prices), but earlier Git objects remain reachable until the maintainer either (a) explicitly authorizes a coordinated `git filter-repo` history cleanup + force-push + GitHub cache purge, or (b) secures written broker redistribution permission.
2. **QNX Non-Commercial Runtime License Scope**: Local QNX SDP 8.0 Build 141 and QSTI QEMU Build 50 are activated under a non-commercial QNX Everywhere license (`product-type 12`). Maintainer must confirm that the intended hackathon/VDS runtime environment complies with all accepted QNX Everywhere license terms before any further QNX target deployment; no further QNX runtime experiments are performed in Phase 2E.

---

## Devpost Project Description (English)
**TradeRT** is a reproducible real-time order-path benchmark and financial infrastructure testing laboratory for **QNX 8.0**. In electronic trading infrastructure, low average latency alone does not guarantee predictable tail latency or safe pre-trade risk enforcement under CPU contention and market bursts.

TradeRT replays synthetic and historical market quotes (`100,000` genuine `US100.cash` NASDAQ ticks at exact `0.01` integer precision) through a zero-I/O, bounded-integer C++17 pre-trade risk engine and benchmarks a **QNX-native synchronous microkernel IPC path** (`ChannelCreate`, `ConnectAttach`, `MsgSend`, `MsgReceive`, `MsgReply`) against an in-process direct control path.

**Key verified capabilities on QNX 8.0.0 x86_64 (QEMU 11.1.0 TCG, 2 vCPU)**:
- **100% deterministic risk equivalence** across `direct` and `native` IPC (`44,415` fills, `27,277` notional rejects, `11,312` quantity rejects, `9,512` spread rejects, `7,484` position rejects on 100,000 `US100.cash` ticks; `200,000`-event multi-repeat position reset verified).
- **Controlled CPU stress & QNX priority inheritance (4-way 5× interleaved matrix)**: Under identical 2-worker 80% CPU contention, elevating only the server thread (`rr:15`) gave no consistent improvement (`888.6` vs `875.8` misses) because the client thread remained at priority `10`. Elevating the client thread or both (`--sched-scope client|both`, `rr:15`) triggered QNX Neutrino `MsgSend` priority inheritance, reducing `p99` from `693.46 ± 440.13 µs` to `70.67 ± 16.54 µs` and `1000 µs` misses from `875.8` to `6.0–7.2` (with `2.7×` higher throughput).
- **Separate-process isolation (`tradert_riskd` + `native-proc`) & QNX kernel tracing (`tracelogger`)**: Verified cross-process `name_attach`/`name_open`/`MsgSend` equivalence (`100,000/100,000` identical events, fail-closed on service loss) and decoded QNX kernel traces (`scripts/analyze_qnx_trace.py`).
- **Market burst, crisis & emergency kill switch**: Scripted crisis replay activates `KILL_SWITCH` at tick `30,000` (blocking `30,000` orders with zero position mutation) and performs controlled recovery at tick `60,000`.
- **Independent verification & offline terminal dashboard**: `tools/verify_run.py` audits every CSV row and metadata JSON sidecar; `tools/benchmark.py` computes multi-budget SLA compliance (`50`–`1000 µs`) and automatic PASS/FAIL verdicts; `tools/report.py` renders a standalone 13-section offline financial-terminal HTML dashboard with zero external dependencies.

**Honest limitations**: All executions are simulated (no live brokerage or PnL claims). QNX target measurements were captured under QEMU software emulation (`-accel tcg`), demonstrating real QNX 8.0.0 IPC and scheduling behavior without claiming hard-real-time guarantees from QEMU.

---

## Demo Video Storyboard (2:45 — 7 Core Scenes)
1. **0:00–0:20 — Problem & Architecture**: Why tail latency and deterministic pre-trade risk control matter for financial infrastructure; TradeRT architecture diagram.
2. **0:20–0:45 — QNX 8.0.0 Target & Historical NASDAQ Input**: Show `uname -a` (`QNX noname 8.0.0 ... x86_64`), `./engine_test` (`Risk tests PASS`), and 100,000 `US100.cash` ticks entering `tradert` with `--risk-profile nasdaq`.
3. **0:45–1:05 — Native QNX IPC vs Direct Control**: Run `direct` and `native` modes; highlight identical `44,415` fills / `55,585` rejects and explicit IPC latency cost.
4. **1:05–1:30 — Controlled CPU Stress & QNX Priority Inheritance**: Compare 4-way 5× interleaved results under 2×80% CPU stress (default & server-only ~`880` misses vs client/both `rr:15` `6–7` misses, `p99` `693 µs` → `71 µs`).
5. **1:30–1:55 — Market Burst & Crisis Emergency Kill Switch**: Run `--replay-mode crisis --kill-at-tick 30000 --recover-at-tick 60000`; show `30,000` `KILL_SWITCH` rejects with frozen position and clean recovery.
6. **1:55–2:30 — Offline 13-Section Financial-Terminal Dashboard**: Open `examples/qnx_dashboard.html` offline; walk through interactive timeline, idle vs stressed chart, priority comparison, multi-budget SLA matrix, PASS/FAIL verdicts, and risk scenarios.
7. **2:30–2:45 — Reproducibility, Codelab & Honest Limitations**: Show `docs/CODELAB.md`, SHA-256 checksums, MIT repo, and explicit QEMU TCG disclosure.

---

## English Presentation Deck Outline (8 Slides)
1. **Title**: TradeRT — Real-Time Order Path & Financial Infrastructure Lab for QNX 8.0
2. **Problem**: Tail latency spikes under contention + pre-trade risk failures in financial order paths
3. **Architecture**: C++17 integer risk engine + QNX `MsgSend`/`MsgReceive`/`MsgReply` + bounded CPU stress + Python verification/dashboard
4. **Real Market Data**: 100,000 genuine `US100.cash` ticks (`scale=100`, zero rounding) & configurable risk profiles
5. **QNX 8.0.0 4-Way Priority Matrix & Kernel Trace**: Default/server-only (`p99 ~693 µs`, `876` misses) vs client/both `rr:15` (`p99 71 µs`, `6–7` misses) via QNX priority inheritance + `tracelogger` summary + `tradert_riskd` fail-closed isolation
6. **Crisis & Kill Switch**: Deterministic `KILL_SWITCH` activation, zero position mutation, controlled recovery, 100% direct/native equivalence
7. **Offline Terminal Dashboard & Codelab**: 13-section standalone HTML terminal (`examples/qnx_dashboard.html`) + `docs/CODELAB.md`
8. **Verification, Honest Limitations & Reproducibility**: QEMU TCG disclosure, SHA-256 evidence, CI & MIT repo

## Required Screenshots (Capture from `examples/qnx_dashboard.html` & Terminal)
1. QNX 8.0.0 terminal showing `uname -a`, `./engine_test`, and `us100_native_stress_rr15` run.
2. Dashboard Executive Overview + Interactive Market & Order Replay Timeline (Sections 1–2).
3. Dashboard Idle vs Stressed + Default vs Elevated QNX Scheduling Comparison (Sections 3–4).
4. Dashboard Multi-Budget SLA Matrix + Automatic PASS/FAIL Verdicts (Sections 7–8).
5. Dashboard Position History + Kill-Switch Events + Risk Scenario Comparison (Sections 10–12).
