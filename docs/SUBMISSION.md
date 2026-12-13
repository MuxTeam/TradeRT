# TradeRT BlackBox — Devpost Submission, Presentation & 3-Minute Demo Package

Official site: https://qnx.devpost.com/ | Target Categories: **Grand Prize**, **Best Developer Tooling & Host Tools**, **Best Use of QNX-Specific Technologies**, and **Codelab / Tutorial** (`docs/CODELAB.md`).

> **Compliance & Release Blockers (Must Be Resolved Before Public Finalization)**
> 1. **Historical Market Data in Earlier Git History (`141c83d`)**: Commit `141c83d` (merged via `4ed2991`) committed `examples/qnx_dashboard.html` with `3,311` downsampled `US100.cash` (`FTMO-Demo`) bid/ask prices. Current `HEAD` and all public release artifacts contain **zero** raw broker quotes, but earlier Git objects remain reachable until the maintainer authorizes a coordinated history cleanup or obtains written redistribution permission.
> 2. **QNX Non-Commercial Runtime License Scope**: Local QNX SDP 8.0 Build 141 + QSTI QEMU Build 50 are activated under a non-commercial license (`product-type 12`). Maintainer confirmation of runtime authorization is required before running live QNX target tests for Phase 3.1/4 additions (`FR-34` live latch, `FR-38` durable restart, `FR-43`/`FR-48` live QNX capture).
> 3. **Manual Video Recording Required**: `ffmpeg` / screen-recording capture is not installed on this headless build VDS. A complete recording-ready 2:45 script, storyboard, `.srt` subtitles, and verified dashboard screenshot sequence are packaged under `submission/demo/`; manual screen recording & YouTube upload remain required before final Devpost submission.

---

## 1. Devpost Submission Copy (English)

### Project Name
**TradeRT BlackBox**

### Tagline
**Real-Time Incident Intelligence for QNX — Detect. Diagnose. Reproduce. Validate.**

### Inspiration
Real-time systems on QNX—from financial order gateways to robotics controllers and automotive ECUs—rarely fail from slow average latency. They fail from rare, hard-to-reproduce tail-latency spikes, priority inversions, hung IPC services, and ambiguous timeouts. When a production or lab incident occurs, engineers often lose hours guessing at causes because application logs, kernel traces, and reproduction scripts live in separate worlds. We built **TradeRT BlackBox** so QNX developers can capture low-overhead incident timelines, diagnose failures with transparent evidence-backed rules, package deterministic synthetic reproductions, and statistically validate fixes before shipping.

### Problem Statement
1. **Invisible scheduling & IPC failures**: Under CPU contention, misconfigured priorities or disabled priority inheritance can spike tail latency by orders of magnitude while average latency still looks healthy.
2. **Unsafe timeout handling**: A client-side IPC timeout does not prove the server left state unchanged; naive automatic retries risk duplicate execution or silent state corruption.
3. **Non-reproducible bug reports**: Teams struggle to share portable, privacy-safe failure reproductions and verify that a fix actually preserved functional equivalence.

### What It Does
**TradeRT BlackBox** is a reusable QNX 8.0 reliability, performance, and incident-intelligence laboratory (48 functional requirements, feature-frozen) using financial pre-trade risk processing as its reference workload alongside a domain-neutral `ipc_ping_demo`:
- **Detect (`FR-43`, `FR-48`)**: Single-header C++17 circular `FlightRecorder` (`include/blackbox.hpp`, zero hot-path allocations, measured `~35 ns/event`) captures pre/post-incident windows and drop counts.
- **Diagnose (`FR-44`, `FR-45`)**: `scripts/blackbox.py diagnose` correlates application metadata with QNX `tracelogger` kernel summaries (explicitly disclosing unsynchronized clock domains) and applies transparent rules for priority inversion, IPC timeouts (`UNKNOWN_OUTCOME`), watchdog safe-halts, and deadline violations—always citing evidence, confidence, limitations, and remediation.
- **Reproduce (`FR-46`)**: `scripts/blackbox.py package` & `replay` export SHA-256-verified synthetic incident packages (zero private market data), reject tampered/incompatible packages, and separate deterministic functional reproduction from nondeterministic timing.
- **Validate (`FR-47`)**: `scripts/blackbox.py validate-fix` compares multi-repetition before/after runs, enforcing workload config parity, reason-breakdown/CSV decision-sequence equivalence, and dataset checksums.
- **Advise & Inspect (`FR-39`, `FR-26`)**: Rule-based configuration advisor (no AI) plus a 13-section standalone offline HTML engineering dashboard (`examples/qnx_dashboard.html`) with Guided Public Demo Mode.

### How We Built It
Pure **C++17 standard library + QNX Neutrino native APIs**, **CMake**, **Python 3 standard library**, and **standalone offline HTML/CSS/SVG/JS** (zero React/Node/CDNs, zero databases, zero external AI APIs).

### QNX-Specific Technologies Used
- **Synchronous Message Passing**: `ChannelCreate`, `ConnectAttach`, `MsgSend`, `MsgReceive`, `MsgReply`.
- **Priority Inheritance Laboratory**: Opt-in `_NTO_CHF_FIXED_PRIORITY` vs default QNX priority inheritance, measuring effective server priority during IPC via `pthread_getschedparam`.
- **Bounded IPC Timeouts**: `TimerTimeout(CLOCK_MONOTONIC, _NTO_TIMEOUT_SEND | _NTO_TIMEOUT_REPLY, ...)` with `_NTO_CHF_UNBLOCK` intentionally omitted so hung servers cannot trap timed-out clients.
- **Separate-Process Isolation**: `tradert_riskd` using `name_attach` / `name_open` with fail-closed client handling.
- **Native Pulse/Timer Watchdog**: `tradert_watchdog` using `timer_create` + `MsgReceivePulse` to drive `STARTING → HEALTHY → DEGRADED → HALTED_SAFE`.
- **Kernel Tracing**: QNX `tracelogger` + `traceprinter` decoded by `scripts/analyze_qnx_trace.py`.

### Challenges We Ran Into
- **Misleading single-run scheduling results**: Early single-run tests suggested server-only priority elevation helped; 5× interleaved testing proved server-only `rr:15` gave `888.6` vs `875.8` misses because the client remained at priority 10. Elevating the client (or both) triggered QNX priority inheritance and dropped misses to `6–7`.
- **Clock-domain honesty**: QNX `tracelogger` uses CPU cycle counters while C++ uses `steady_clock`; rather than fabricating per-event joins, we explicitly label correlation as `UNSYNCHRONIZED_DOMAINS_AGGREGATE_CORRELATION`.
- **Honest unknown outcomes**: A timed-out IPC call cannot prove unchanged server position, so we explicitly output `position_after: null`, halt fail-closed, forbid auto-retry, and require journal reconciliation.

### Accomplishments That We're Proud Of
- **Genuine QNX 8.0.0 5× Priority Inheritance proof (QEMU TCG, 100,000 events)**: Removing `_NTO_CHF_FIXED_PRIORITY` reduced average `1000 µs` deadline misses from **`670.4` to `3.8` (`-99.43%`)**, mean `p99` latency from **`151.69 µs` to `54.80 µs` (`-63.87%`)**, and boosted throughput from **`17,789` to `66,042 ops/s` (`+271.26%`)** with identical `44,415` fills / `55,585` rejects.
- **Domain-neutral reuse**: `ipc_ping_demo` verified on QNX 8.0.0 (`5,000` pings, `p50=17.12 µs`, `p99=106.34 µs`, `0` misses) and integrated with `include/blackbox.hpp` in <15 lines of code.
- **Zero-dependency reproducibility**: One command (`python scripts/reproduce.py --mode host`) builds, tests (CTest + 13 Python tests), runs fault scenarios, and generates a checksummed evidence manifest on synthetic data alone.

### What We Learned
Real-time tooling earns trust through honesty: separating deterministic functional verification from nondeterministic latency, reporting unfavorable 4-way scheduling experiments alongside favorable ones, disclosing QEMU TCG emulation limits, and failing closed when state is uncertain.

### What's Next
- Bare-metal QNX 8.0 hardware benchmarking (e.g., Raspberry Pi 4 / x86_64 physical target) once authorized.
- Hardware-synchronized kernel/application trace markers (`TraceEvent`) for sub-microsecond cross-domain correlation.
- Live QNX runtime verification of Phase 3.1/4 latch, durable journal restart, and on-target `FlightRecorder` capture.

### Built With
`C++17`, `QNX SDP 8.0`, `QNX Neutrino IPC`, `QNX tracelogger`, `CMake`, `Python 3 (stdlib)`, `HTML5 / CSS3 / SVG / Vanilla JS`

### Installation & Reproduction
```sh
git clone https://github.com/MuxTeam/TradeRT.git
cd TradeRT
python scripts/reproduce.py --mode host --out-dir results/evidence_package
```
Open `examples/qnx_dashboard.html` offline in any modern browser. Full tutorial: `docs/CODELAB.md`.

### Links
- **Repository**: https://github.com/MuxTeam/TradeRT
- **Codelab**: https://github.com/MuxTeam/TradeRT/blob/main/docs/CODELAB.md
- **Demo Video**: `[PLACEHOLDER — Upload 2:45 recording from submission/demo/ to YouTube]`

---

## 2. English Presentation (8 Slides + Speaker Notes)
Editable offline deck: `submission/presentation/TradeRT_BlackBox_Deck.html` (keyboard arrow navigation + browser Print-to-PDF) and source `submission/presentation/SLIDES.md`.

1. **Slide 1 — TradeRT BlackBox: Real-Time Incident Intelligence for QNX** (*Detect. Diagnose. Reproduce. Validate.*): Reusable QNX 8.0 reliability lab with financial order processing as reference workload + domain-neutral IPC ping demo.
2. **Slide 2 — The Problem**: Tail-latency spikes, hidden priority inversions, hung IPC services, and non-reproducible bug reports break mission-critical QNX systems even when average latency looks fine.
3. **Slide 3 — The Solution**: 4-stage loop—`FlightRecorder` (`~35 ns/event`, 0 hot-path allocs) → Evidence-Based Diagnosis → Portable Synthetic Reproduction Packages → Statistical Before/After Fix Validator.
4. **Slide 4 — QNX 8.0 Native Architecture**: `ChannelCreate`/`MsgSend`/`MsgReply`, `TimerTimeout` fail-closed waits, `tradert_riskd` (`name_attach`/`name_open`), `tradert_watchdog` (pulses/timers), and `tracelogger`.
5. **Slide 5 — Controlled QNX 8.0.0 Priority Inheritance Experiment (5× Interleaved, QEMU TCG)**: `670.4 → 3.8` misses (`-99.43%`), `151.69 → 54.80 µs` p99 (`-63.87%`), `17,789 → 66,042 ops/s` (`+271.26%`), plus the honest unfavorable server-only result (`888.6` misses).
6. **Slide 6 — Service Failure, Watchdog & Fail-Closed Protection**: `TimerTimeout` → `UNKNOWN_OUTCOME` (`position_after: null`, no auto-retry), `tradert_watchdog` `HALTED_SAFE` (~200 ms after `kill -9`), CRC32 write-ahead journal.
7. **Slide 7 — Developer Workflow & Industry Applicability**: One header (`include/blackbox.hpp`) integrated into domain-neutral `ipc_ping_demo` (QNX 8.0.0: 5,000 pings, 0 misses) for robotics, automotive, industrial control, and avionics.
8. **Slide 8 — Evidence, Reproducibility & Honest Limitations**: `python scripts/reproduce.py`, 48/48 FRs frozen, 13-section offline dashboard, English Codelab, explicit QEMU TCG & compliance disclosures.

---

## 3. Three-Minute Demo Video Plan (Target: 2m 45s)
Full script, storyboard, click sequence, `.srt` subtitles, screenshot sequence, and recording checklist are stored in `submission/demo/`:
- **00:00–00:15**: Problem & TradeRT BlackBox introduction (`Detect. Diagnose. Reproduce. Validate.`).
- **00:15–00:35**: QNX 8.0 native architecture (`MsgSend`, `_NTO_CHF_FIXED_PRIORITY`, `TimerTimeout`, `tradert_watchdog`, `tracelogger`).
- **00:35–01:20**: BlackBox Incident Center — open QNX 8.0.0 Priority Inversion incident, inspect supporting evidence, unsynchronized kernel trace note, and remediation.
- **01:20–01:45**: Priority Inheritance Laboratory — 5× QNX results (`670.4 → 3.8` misses, `151.69 → 54.80 µs` p99, `+271.26%` throughput) + `FIX_VALIDATED` + unfavorable 4-way server-only result.
- **01:45–02:15**: Chaos Engineering & Watchdog — synthetic timeout incident timeline, `UNKNOWN_OUTCOME` fail-closed state (`position_after: null`), `HALTED_SAFE` timeline.
- **02:15–02:35**: Portable synthetic reproduction package (SHA-256 verified, zero private data) + domain-neutral `ipc_ping_demo` integration.
- **02:35–02:50**: One-command reproduction, English Codelab, honest QEMU TCG disclosure, and closing value proposition.
