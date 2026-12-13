# Roadmap — Phase 1 Status & Phase 2 Competitive Sprint

**Baseline**: `main` at `dc4e5a7` (`Merge pull request #4 from MuxTeam/feat/core-data-qnx`).
**Submission Deadline**: 2026-12-15 14:00 EST (22:00 Turkey time). Target internal freeze at least 3 hours prior.

## Completed Milestones & Current Blockers
- **Phase 0 & Phase 0.2 (Done)**: Shared foundation, frozen v1 CSV/CLI contracts, host CI (`ubuntu-latest`, `windows-latest`), and 60/40 ownership merged to `main` (`dec0a3f`).
- **Phase 1 — Host Core & Historical Data (Done, `dc4e5a7`)**: C++17 engine, QNX native IPC transport (with explicit shutdown & `static_assert`s), configurable `--max-*` risk limits, NASDAQ boundary/overflow unit tests, standalone Windows MinGW build, and 100,000 genuine `US100.cash` (`scale=100`, `FTMO-Demo`) ticks normalized and verified on Windows host (`FILLED=44,415`, `NOTIONAL=27,277`, `QUANTITY=11,312`, `SPREAD=9,512`, `POSITION=7,484`).
- **Active Blocker (P0)**: QNX SDP 8.0 + QEMU Quick Start Target Image installation requires manual **myQNX** account authentication and non-commercial license activation (QEMU `11.1.0` is already installed on Windows VDS; software emulation `-accel tcg` ready because nested KVM/WHPX is unavailable).

## Phase 2 Competitive Sprint (~6 Additional Development Hours)

Target ~6 hours adjusted to actual deadline and QNX environment availability. **Do not start Phase 2B coding or create individual contributor branches until Phase 2A is explicitly approved.**

| Stage | Target | Person 1 — Tech Lead, Core Engine & QNX (~60%) | Person 2 — Benchmark, Dashboard & Submission (~40%) | Exit Gate |
|---|---|---|---|---|
| **Phase 2A — Competitive Foundation** *(Current)* | ~0.5h | Sync `main` (`dc4e5a7`), update docs (`FR_LIST`, `ROADMAP`, `README`, `AGENTS`, `ARCHITECTURE`, `API_CONTRACT`, `GITHUB_WORKFLOW`), define interfaces & ownership on `feat/competitive-foundation` | Review contracts, experiment matrix, and verifier/dashboard interfaces | `scripts/verify_host.py` PASS, PR merged to `main`, explicit user approval |
| **Phase 2B — Parallel Implementation** | ~2.5h | Branch `feat/p2-core-qnx`: bounded CPU stress generator (FR-15), QNX scheduling policy/priority (FR-16), paced/burst/crisis replay (FR-17, FR-18, FR-30), kill switch & recovery (FR-19, FR-20), risk profiles (FR-21), `--meta-out` JSON, unit tests | Branch `feat/p2-bench-dashboard`: `tools/benchmark.py` (FR-22..25), multi-budget SLA & PASS/FAIL verdicts, `tools/verify_run.py` configurable limits & kill-switch audit (FR-32), dashboard comparison views (FR-26, FR-27) | Independent host unit tests & `verify_host.py` PASS on both branches |
| **Phase 2C — QNX & Crisis Integration** | ~1.5h | Install QNX SDP 8.0 & x86_64 QEMU image (post-myQNX auth), cross-build `build/qnx/`, execute 8-experiment matrix & market crisis/kill-switch on QNX 8.0, verify direct vs native equivalence, deliver verified CSV/JSON/checksums + `docs/QNX_EVIDENCE.md` | Ingest verified QNX CSVs & metadata JSON, run `verify_run.py` cross-checks, verify statistical consistency & zero discrepancies | Genuine QNX `direct.csv` + `native.csv` + metadata + `uname -a` verified |
| **Phase 2D — Product Completion** | ~1.0h | Fix any QNX/core defects; optional P2 (`FR-28` kernel trace, `FR-29` process isolation) **only if P0 & QNX are 100% done** | Complete 13-section offline financial-terminal dashboard, risk scenario comparisons, PASS/FAIL verdicts, English QNX Codelab (`docs/CODELAB.md`, FR-31), English presentation & <3 min demo video (`docs/SUBMISSION.md`) | All P0 + prioritized P1 artifacts complete & verified offline |
| **Phase 2E — Final Release** | ~0.5h | Feature freeze, final technical QA, PR review, merge & clean-clone check | Final QA, CI verification, Devpost submission text & video upload | Passing CI (`ubuntu-latest`, `windows-latest`), clean `main`, submitted |

## Phase 2 Branch & Non-Overlapping File Ownership (~60% / ~40%)
- **Phase 2A (shared planning branch)**: `feat/competitive-foundation` -> PR to `main`.
- **Phase 2B+ (after explicit approval)**:
  - **Person 1 (`feat/p2-core-qnx`, ~60%)**: `include/`, `src/`, `CMakeLists.txt`, `scripts/build_qnx.sh`, `tests/engine_test.cpp`, `tools/import_mt5.py`, `data/`, `docs/QNX_EVIDENCE.md`. *(Person 1 is never assigned presentation or demo video preparation.)*
  - **Person 2 (`feat/p2-bench-dashboard`, ~40%)**: `tools/benchmark.py` (new), `tools/verify_run.py`, `tools/report.py`, `tests/test_tools.py`, `examples/`, `docs/CODELAB.md` (new), `docs/SUBMISSION.md`, offline dashboard assets.
  - **Shared (agreed single PR only)**: `AGENTS.md`, `README.md`, `docs/API_CONTRACT.md`, `docs/ARCHITECTURE.md`, `docs/FR_LIST.md`, `docs/ROADMAP.md`, `docs/GITHUB_WORKFLOW.md`, `scripts/verify_host.py`, `.github/workflows/ci.yml`.

## Scope Cut Order (Strict)
1. Cut **P2** first (`FR-28` kernel tracing, `FR-29` separate-process risk service).
2. Cut optional **P1** visual polish (extra chart styling, extra scenario presets).
3. **Never cut**: P0 core/QNX native IPC proof, real QNX target execution evidence, risk & kill-switch correctness tests, truthful disclosures, English Codelab (if targeting Codelab award), or final submission video/package.
