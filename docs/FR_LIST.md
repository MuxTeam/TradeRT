# Functional and non-functional requirements

Status: common foundation implementation on host unless specified. Ownership applies only after Phase 0 approval. P0 = mandatory; P1 = desirable only after P0.

| ID | Requirement | Priority | Owner | Acceptance |
|---|---|---|---|---|
| FR-01 | MT5 tick CSV normalization & provenance | P0 | 1 | Exact integer prices, relative ms, sparse quotes carried forward; reject OHLC |
| FR-02 | Ordered quote replay | P0 | 1 | One order per tick, reject unordered/invalid inputs |
| FR-03 | Deterministic buy/sell stimuli | P0 | 1 | Repeatable IDs and sides |
| FR-04 | Quantity/invalid order check | P0 | 1 | Invalid and oversize tests pass |
| FR-05 | Position limits | P0 | 1 | Reject without changing position |
| FR-06 | Spread/notional limits | P0 | 1 | Reject with distinct reason |
| FR-07 | Simulated execution | P0 | 1 | Buy at ask, sell at bid; no external orders |
| FR-08 | Native QNX IPC | P0 | 1 | Cross-build and run native suite on QNX 8.0 (pending) |
| FR-09 | Monotonic order-path timing | P0 | 1 | Measured ns, documented interval |
| FR-10 | CSV audit | P0 | 1 | All attempts have reason, position, latency, provenance |
| FR-11 | Offline report | P0 | 2 | Open standalone HTML without network |
| FR-12 | Latency percentiles | P0 | 2 | p50/p95/p99/max calculated from all rows |
| FR-13 | Direct/native comparison | P1 | Both | Same QNX target, workload and budget; actual reports side by side |
| FR-14 | Budget miss analysis | P0 | Both | Count measured latency > budget_us*1000 |

## NFR
- NFR-01: single-command host build/test, no third-party dependencies beyond compiler/CMake/Python.
- NFR-02: no execution of live orders; no account credentials or raw private data in repo.
- NFR-03: no dynamic allocation or output I/O within measured direct engine logic; IPC costs measured honestly. No timing guarantee.
- NFR-04: strict input bounds (1M ticks, 2M total events); document memory footprint limitation.
- NFR-05: QNX native code compiled conditionally; direct path works on host; native path refuses host execution.
- NFR-06: reproducible tests and public licensed source; exact version and target evidence.
- NFR-07: English demo/report and concise documentation; Turkish team instructions in roadmap.

- NFR-08: shared foundation gate validates the full audit, deterministic workload and host refusal of native mode; Linux/Windows CI configured.
