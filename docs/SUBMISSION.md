# TradeRT BlackBox — Devpost Submission, Presentation & 3-Minute Demo Package

Selected Category: Developer Tooling & Host Tools

**Bonus awards** — Best use of QNX-specific Technologies and Best Codelab ([English tutorial](CODELAB.md)).

[Official hackathon site](https://qnx.devpost.com/) · [MIT license for the original source](../LICENSE)

> **Release status and remaining submission tasks**
> 1. **Historical market data** — [The release audit](QNX_EVIDENCE.md#L119) reports 3,311 historical quote samples in an earlier dashboard revision (`141c83d`). The GitHub API returned this revision even though the local clone could not resolve it. The maintainer must check retained Git and pull request history and resolve redistribution rights before finalization.
> 2. **Live QNX verification completed** — On 2026-12-14, the team verified watchdog latch enforcement (FR-34), durable journal restart (FR-38), automated reproduction (FR-41) and on-target recording (FR-43 and FR-48) on QNX 8.0.0 x86_64 under QEMU TCG. See the [target results](QNX_EVIDENCE.md#L159-L164).
> 3. **Demo video** — Record the authorized QNX run, publish the video on YouTube and replace the placeholder below before submission.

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

### Evidence of QNX Use

The [QNX execution log](QNX_EVIDENCE.md) covers the original experiments and the [2026-12-14 live verification](QNX_EVIDENCE.md#L153). The [offline dashboard](../examples/qnx_dashboard.html) embeds the earlier priority experiment, trace summaries, watchdog timeline and fault reports. The [priority comparisons](#priority-inheritance-results) below link to the separate live demo JSON summaries. Full target audit CSVs remain outside the repository.

| Source and function | QNX operation | Recorded output |
|---|---|---|
| [src/transport.cpp](../src/transport.cpp#L378) · `Native::Native`, `Native::serve` | `ChannelCreate` selects the channel flags and `ConnectAttach` connects the client. The server uses `MsgReceive`, `pthread_getschedparam` and `MsgReply`. | [Priority experiment](QNX_EVIDENCE.md#L95) · Server priority stayed at 10 with fixed priority and reached 18 with inheritance. |
| [src/transport.cpp](../src/transport.cpp#L244) · `timed_msgsend` | `TimerTimeout` bounds the send and reply phases of `MsgSend`. | [Timeout experiment](QNX_EVIDENCE.md#L104) · `ETIMEDOUT` at 31 ms, classified as `UNKNOWN_OUTCOME`. |
| [src/transport.cpp](../src/transport.cpp#L521) · `NativeProc::NativeProc` and [src/riskd.cpp](../src/riskd.cpp#L84) · `main` | The client uses `name_open`. The separate risk process registers with `name_attach` and handles requests through `MsgReceive` and `MsgReply`. | [Separate-process results](QNX_EVIDENCE.md#L85) · See the dashboard’s IPC Performance section. |
| [src/watchdog.cpp](../src/watchdog.cpp#L72) · `main` | `timer_create` and `MsgReceivePulse` drive heartbeat checks using `TimerTimeout` and `MsgSend`. | [Watchdog timeline](QNX_EVIDENCE.md#L103) · `wd_fault.json` recorded `DEGRADED` at 1,102 ms and `HALTED_SAFE` at 1,201 ms. |

The [live watchdog test](QNX_EVIDENCE.md#L161) wrote a halt latch. A subsequent request stopped with `HALTED_FAIL_CLOSED` and zero fills. A separate restart test restored position and duplicate detection state from the journal. The team also captured `FlightRecorder` output on the target from both `tradert` and `ipc_ping_demo`.

### Build & Run on QNX

The [recorded toolchain and target](QNX_EVIDENCE.md#L9) used **QNX SDP 8.0 Stable Build 141**, Quick Start Target Image for QEMU **Build 50**, and **QNX 8.0.0 x86_64** on QEMU 11.1.0 TCG with two virtual CPUs and 1 GB RAM. The compiler was `q++` 12.2.0 with the `gcc_ntox86_64` variant.

From the repository root on a licensed development host, follow the [SDP setup](CODELAB.md#L14) and [cross-build instructions](../README.md#L34).

```sh
source ~/qnx800/qnxsdp-env.sh
q++ -V
bash scripts/build_qnx.sh gcc_ntox86_64
```

On an authorized system, boot the x86_64 QEMU image. Transfer `build/qnx/tradert`, `build/qnx/engine_test` and `data/sample_ticks.csv` to the same directory on the target. Run the following there using the [documented positional CLI](../README.md#L24).

```sh
uname -a
./engine_test
./tradert sample_ticks.csv /tmp/direct.csv direct 1 1000 synthetic
./tradert sample_ticks.csv /tmp/native.csv native 1 1000 synthetic
```

Check the OS and architecture in `uname -a`, look for [`Risk tests PASS`](QNX_EVIDENCE.md#L35) and inspect the transport mode in each CSV. Follow the [target reproduction workflow](CODELAB.md#L173) for automated runs.

**FR-41** — [The live automated run](QNX_EVIDENCE.md#L164) cross-built five binaries, independently checked native and direct CSVs plus metadata, and reported `QNX reproduction PASS -> manifest.json`.

### Challenges We Ran Into
- **Scheduling under load** — The [five interleaved trials per configuration](QNX_EVIDENCE.md#L71) averaged 875.8 deadline misses at default priorities and 888.6 with only the server elevated. Elevating only the client averaged 6.0 misses. Elevating both averaged 7.2.
- **Clock-domain honesty**: QNX `tracelogger` uses CPU cycle counters while C++ uses `steady_clock`; rather than fabricating per-event joins, we explicitly label correlation as `UNSYNCHRONIZED_DOMAINS_AGGREGATE_CORRELATION`.
- **Honest unknown outcomes**: A timed-out IPC call cannot prove unchanged server position, so we explicitly output `position_after: null`, halt fail-closed, forbid auto-retry, and require journal reconciliation.

### Accomplishments That We're Proud Of
#### Priority Inheritance Results

All three experiments ran on QNX 8.0.0 x86_64 under **QEMU TCG**. Each comparison starts with fixed server priority and ends with native priority inheritance. The deadline budget was 1,000 µs. Emulated timings establish no physical hardware performance or hard-real-time guarantee.

| Experiment | Deadline misses | Submission p99 | Replay throughput change |
|---|---:|---:|---:|
| [Earlier interleaved set, 2026-12-13](QNX_EVIDENCE.md#L95-L100) · five runs per configuration, means | 670.4 → 3.8 (−99.43%) | 151.69 → 54.80 µs | +271.26% |
| [Live interleaved set, 2026-12-14](QNX_EVIDENCE.md#L156-L160) · five runs per configuration, means | 844.6 → 13.8 (−98.37%) | 418.77 → 91.50 µs (−78.15%) | +268.79% |
| Separate live demo · one [fixed-priority run](evidence/qnx_live_demo/live_demo_pi_fix.json) and one [native inheritance run](evidence/qnx_live_demo/live_demo_pi_inh.json) | 698 → 13 | See individual JSON files | See individual JSON files |

The earlier set retained aggregate JSON results only. The December 14 set retained ten audit CSVs, each with 100,000 events, 44,415 fills and 55,585 rejects. The [dataset and decision-sequence SHA-256 checks](QNX_EVIDENCE.md#L158-L159) passed across 1,000,000 audited rows. The two additional demo CSVs matched the same decision sequence and were excluded from the five-pair means.

#### Reuse and Reproduction

- **Domain-neutral reuse**: `ipc_ping_demo` verified on QNX 8.0.0 (`5,000` pings, `p50=17.12 µs`, `p99=106.34 µs`, `0` misses) and integrated with `include/blackbox.hpp` in <15 lines of code.
- **Zero-dependency reproducibility**: One command (`python scripts/reproduce.py --mode host`) builds, tests (CTest + 27 Python tests on the Windows host with the engine built), runs fault scenarios, and generates a checksummed evidence manifest on synthetic data alone.

### Host Benchmark Findings (Windows, direct transport only)

On Windows 11 AMD64, the Release build at `4dc5363` replayed synthetic ticks through the direct transport. Each size used one separate warm-up invocation and one measured invocation with three replays. All measured orders contributed to the nearest-rank p99. A budget violation means submission latency exceeded 1,000 µs.

| Input ticks | Measured orders | Submission p99 (µs) | Budget violations |
|---:|---:|---:|---:|
| 1,000 | 3,000 | 0.2 | 0 |
| 10,000 | 30,000 | 0.2 | 0 |
| 100,000 | 300,000 | 0.2 | 0 |

The independent verifier in [tools/verify_run.py](../tools/verify_run.py) checked **333,000 measured orders** against the audit CSVs, dataset hashes and benchmark summaries. The local summaries are `results/benchmark/20261213T213034567465Z/summary.json` and `results/benchmark/host100k/direct/summary.json`. Generated results are excluded from Git.

These Windows host measurements provide no comparison with QNX, no claim about QNX performance and no real-time guarantee.

### What We Learned
Real-time tooling earns trust through honesty: separating deterministic functional verification from nondeterministic latency, reporting unfavorable 4-way scheduling experiments alongside favorable ones, disclosing QEMU TCG emulation limits, and failing closed when state is uncertain.

### What's Next
- Bare-metal QNX 8.0 hardware benchmarking (e.g., Raspberry Pi 4 / x86_64 physical target) once authorized.
- Hardware-synchronized kernel/application trace markers (`TraceEvent`) for sub-microsecond cross-domain correlation.
- Repeat the [verified QEMU scenarios](QNX_EVIDENCE.md#L161-L164) on physical hardware to characterize watchdog and restart behavior.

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
- **[Demo Video](https://youtu.be/IekLi_1mI5s?si=M61QuXI97lb3O7qC)**

---

## 2. English Presentation (8 Slides + Speaker Notes)
Use the following eight-slide outline and speaker notes to prepare the deck.

1. **Slide 1 — TradeRT BlackBox: Real-Time Incident Intelligence for QNX** (*Detect. Diagnose. Reproduce. Validate.*): Reusable QNX 8.0 reliability lab with financial order processing as reference workload + domain-neutral IPC ping demo.
2. **Slide 2 — The Problem**: Tail-latency spikes, hidden priority inversions, hung IPC services, and non-reproducible bug reports break mission-critical QNX systems even when average latency looks fine.
3. **Slide 3 — The Solution**: 4-stage loop—`FlightRecorder` (`~35 ns/event`, 0 hot-path allocs) → Evidence-Based Diagnosis → Portable Synthetic Reproduction Packages → Statistical Before/After Fix Validator.
4. **Slide 4 — QNX 8.0 Native Architecture**: `ChannelCreate`/`MsgSend`/`MsgReply`, `TimerTimeout` fail-closed waits, `tradert_riskd` (`name_attach`/`name_open`), `tradert_watchdog` (pulses/timers), and `tracelogger`.
5. **Slide 5 — QNX priority inheritance under QEMU TCG** — Label the earlier five-pair mean (670.4 → 3.8 misses), December 14 five-pair mean (844.6 → 13.8) and separate live demo counts (698 → 13). Explain the December 14 decision-sequence check.
6. **Slide 6 — Service Failure, Watchdog & Fail-Closed Protection**: `TimerTimeout` → `UNKNOWN_OUTCOME` (`position_after: null`, no auto-retry), `tradert_watchdog` `HALTED_SAFE` (~200 ms after `kill -9`), CRC32 write-ahead journal.
7. **Slide 7 — Developer Workflow & Industry Applicability**: One header (`include/blackbox.hpp`) integrated into domain-neutral `ipc_ping_demo` (QNX 8.0.0: 5,000 pings, 0 misses) for robotics, automotive, industrial control, and avionics.
8. **Slide 8 — Evidence, Reproducibility & Honest Limitations**: `python scripts/reproduce.py`, 48/48 FRs frozen, 13-section offline dashboard, English Codelab, explicit QEMU TCG & compliance disclosures.

---

## 3. Three-Minute Demo Video Plan (Target: 2m 45s)
### Recording rules

- Keep the final cut under three minutes. Publish it on YouTube with visibility set to **Public**.
- Show the application running on an authorized QNX target. Capture `uname -a`, the native command and its live output together. Label QEMU emulation and distinguish replayed evidence from live execution.
- Use synthetic inputs. Hide unrelated third-party names and logos, including FTMO, MT5 and broker branding. Keep private paths, account details and credentials off screen.
- Use original narration without copyrighted music.

### Shot list

- **00:00–00:15**: Problem & TradeRT BlackBox introduction (`Detect. Diagnose. Reproduce. Validate.`).
- **00:15–00:35**: Show the live QNX terminal, OS identification and native run. Explain the `MsgSend` and `MsgReply` path.
- **00:35–01:20**: BlackBox Incident Center — open QNX 8.0.0 Priority Inversion incident, inspect supporting evidence, unsynchronized kernel trace note, and remediation.
- **01:20–01:45**: Identify the dashboard’s earlier five-pair mean (670.4 → 3.8 misses). Show the December 14 five-pair result (844.6 → 13.8, `FIX_VALIDATED`) and the separate live demo pair (698 → 13) with their source labels.
- **01:45–02:15**: Chaos Engineering & Watchdog — synthetic timeout incident timeline, `UNKNOWN_OUTCOME` fail-closed state (`position_after: null`), `HALTED_SAFE` timeline.
- **02:15–02:35**: Portable synthetic reproduction package (SHA-256 verified, zero private data) + domain-neutral `ipc_ping_demo` integration.
- **02:35–02:45**: One-command reproduction, English Codelab, honest QEMU TCG disclosure, and closing value proposition.
