# Agent instructions — TradeRT (mandatory)

Goal: complete a reproducible QNX 8.0 order-path benchmark in one focused workday. Read README, docs/FR_LIST.md, docs/ROADMAP.md, docs/API_CONTRACT.md, docs/SUBMISSION.md before edits. No redesign. Starter is not a final submission. Read docs/ARCHITECTURE.md and docs/GITHUB_WORKFLOW.md.

**Current phase: PHASE 0.2 — REVISED COMMON FOUNDATION.** Do not create person-specific branches or execute their tasks until the user explicitly approves the revised baseline. One shared integration branch `feat/foundation-v2`; pair/review instead of overlapping edits. Run `python scripts/verify_host.py` and check QNX SDK access. After approval, apply Phase 1 ownership below.

- Person 1 (Technical Lead, Engine & Data, ~60%, `feat/core-data-qnx`) owns `include/`, `src/`, `CMakeLists.txt`, `scripts/build_qnx.sh`, `tests/engine_test.cpp`, `tools/import_mt5.py`, `data/`, `docs/QNX_EVIDENCE.md`.
- Person 2 (Benchmark, Dashboard & Submission, ~40%, `feat/benchmark-dashboard`) owns `tools/report.py`, `tools/verify_run.py`, `tools/benchmark.py` (when created), `tests/test_tools.py`, `examples/`, `docs/SUBMISSION.md`, and dashboard assets. Person 2 can start immediately on `data/sample_ticks.csv` and host CSVs without waiting for real MT5 data or QNX installation. Shared docs/CI/interface edits require agreement; no parallel writes to same files.
- Freeze v1 CSV columns, reason names, units, CLI and transport interface. If a bug requires change, agree first and update both consumers/tests in one PR.
- Only C++17 standard library + QNX native APIs, Python stdlib and offline HTML. No broker integration, AI, matching order book, cloud, React, databases, accounts, or hardware purchase.
- Actual QNX SDP 8.0 cross-build and target test is P0. Fail fast on native IPC or SDK issues; never disguise host output as QNX. No fake timing, fabricated historical data, claimed hard-real-time guarantee or simulated profit metric. Native mode must fail on non-QNX hosts.
- Risk rejects must not mutate position. Test invalid values, quantity, spread, notional, position, valid buy/sell. All price math uses integers and bounded values. Avoid disk I/O inside timing. Budget misses are observational only.
- Preserve host smoke tests. Add deterministic tests for changes. Report exact commands, outcomes, and blockers. Target evidence must identify platform, architecture, version, timing scope and dataset.
- Git: inspect local/remote state; Phase 0.2 uses `feat/foundation-v2`, Phase 1 uses `feat/core-data-qnx` or `feat/benchmark-dashboard`; PR into main, run CI and merge after review; no force push, no unrequested destructive operations, no credentials or private market data in Git. Do not claim remote actions completed unless verified.
- Scope cut order: visual extras, comparison UI, extra data adapters. Never cut risk tests, truthful results, QNX proof, reproducible instructions, or submission video.
- Stop feature development at hour 8; reserve delivery time. If QNX cannot run, disclose and do not submit unsupported claims. Review final rules independently before submitting.
