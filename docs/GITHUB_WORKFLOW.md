# GitHub Workflow — Phase 2 Parallel Development & Release Gates

## Current Repository Baseline
- `main` is at `dc4e5a7` (Phase 0.2 foundation and Phase 1 host engine, configurable risk limits, NASDAQ data provenance, and Person 2 handoff merged via PRs #1–#4).
- All work uses feature branches and Pull Requests into `main`. Direct pushes to `main` and force-pushes are prohibited.

## Phase 2 Branching Model

### Phase 2A — Competitive Foundation (Current, Planning Only)
- Shared branch: `feat/competitive-foundation` branched from latest `main` (`dc4e5a7`).
- Contains planning, requirements (`FR-15`–`FR-32`), architecture, interface contracts, ownership, and roadmap updates only — **no feature code** and **no individual Phase 2 contributor branches yet**.
- Gate: `python scripts/verify_host.py` passes, PR opened to `main`, GitHub Actions CI (`host (ubuntu-latest)`, `host (windows-latest)`) passes, and user explicitly approves before Phase 2B begins.

### Phase 2B–2E — Parallel Implementation (After Explicit Approval)
1. Both contributors run `git fetch origin && git checkout main && git pull --ff-only origin main`.
2. Create non-overlapping Phase 2 feature branches:
   - **Person 1**: `feat/p2-core-qnx` (`include/`, `src/`, `CMakeLists.txt`, `scripts/build_qnx.sh`, `tests/engine_test.cpp`, `tools/import_mt5.py`, `data/`, `docs/QNX_EVIDENCE.md`)
   - **Person 2**: `feat/p2-bench-dashboard` (`tools/benchmark.py`, `tools/verify_run.py`, `tools/report.py`, `tests/test_tools.py`, `examples/`, `docs/CODELAB.md`, `docs/SUBMISSION.md`, dashboard assets)
3. Keep branches synchronized using `git fetch origin && git merge origin/main` (never `git push --force`).
4. Shared contract/CI files (`docs/API_CONTRACT.md`, `scripts/verify_host.py`, `.github/workflows/ci.yml`, etc.) require mutual agreement and a single coordinated PR.
5. Open focused PRs to `main`, verify CI checks, complete peer review, merge (squash or merge commit per repo settings), and delete merged head branches.

## Mandatory Testing & Release Gates
- **Host CI Gate (Every PR)**: `python scripts/verify_host.py` must pass locally and on GitHub Actions (`host (ubuntu-latest)` and `host (windows-latest)`).
- **Determinism & Correctness Gate**: All new C++ engine/stress/kill-switch/scheduling features require deterministic unit tests in `tests/engine_test.cpp`; all new Python verifier/benchmark/report logic requires deterministic tests in `tests/test_tools.py`.
- **QNX Evidence Gate (Pre-Submission)**: Host CI is explicitly **not** QNX CI. Final release requires verified QNX 8.0 target execution (`uname -a`, `engine_test`, `direct.csv`, `native.csv`, SHA-256 checksums) recorded in `docs/QNX_EVIDENCE.md`.
- **Security & Licensing Gate**: Never commit PATs, credentials, myQNX passwords/license keys, QNX SDK binaries, QNX OS images, build outputs (`build/`, `results/`), or restricted broker market feeds (`data/private/`).

## Repository Settings & Submission Guardrails
- Default branch `main`; protect against force-push and deletion; require PR + passing `host (ubuntu-latest)` and `host (windows-latest)` checks.
- Do not auto-submit to Devpost. Maintainer verifies official rules, non-commercial QNX license compliance, final source, target evidence, Codelab, and demo video before submission.
