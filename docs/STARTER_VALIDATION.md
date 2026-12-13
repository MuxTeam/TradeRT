# Foundation validation — v0.2.0 candidate

Executed locally on Linux with GNU C++ 14.2.0: `python scripts/verify_host.py`.

- CMake Release build: PASS.
- C++ risk test: 1/1 PASS; Python unit tests: 4/4 PASS.
- Two independent 1,600-event synthetic runs: each 1,100 filled, 500 rejected.
- Independent audit: PASS; all 1,600 deterministic outcomes identical across runs.
- HTML dashboard generation: PASS.
- Crossed quote CSV rejection: PASS; host native IPC refusal: PASS.

This is a host-only baseline, not a QNX benchmark. Windows CI is configured but not run here. No real MT5 data provided; no GitHub remote or branch protection configured in this environment. QNX SDP build and actual target execution remain pending. Candidate tag does not mean user has approved Phase 1.
