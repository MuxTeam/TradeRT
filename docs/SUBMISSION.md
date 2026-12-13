# Final delivery checklist

Official site: https://qnx.devpost.com/ | Rules: https://qnx.devpost.com/rules | Deadline: 2026-12-15 14:00 EST = 22:00 Turkey time. Proposed category: Developer Tooling & Host Tools, because TradeRT benchmarks and tests order handling on QNX, not a standalone general fintech service. Category fit ultimately determined by judges.

- [ ] Both team members registered and added; confirm eligibility.
- [ ] Public repo with MIT license, source, assets, build/run instructions and no secrets/private quotes.
- [ ] QNX 8.0 target proof (native IPC, actual tests, output, environment) in QNX_EVIDENCE.md.
- [ ] Real historical ticks only if available and permitted; otherwise clearly label synthetic.
- [ ] End-to-end report regenerated from real target output, honest limitations.
- [ ] Public YouTube demo under 3 minutes, no unlicensed music or third-party marks.
- [ ] Devpost project text, one category, repo and video URLs, team member details, submit before deadline.

## English draft (edit after actual validation)
TradeRT is a reproducible order-path benchmarking tool for QNX 8.0. It replays quote data, applies bounded pre-trade risk checks, and visualizes order outcomes and measured latency. Its native mode sends synchronous messages to a risk-engine thread through the QNX microkernel. It is designed to help engineers investigate the timing and correctness of a safety-sensitive financial workload. All executions are simulated. No hard-real-time guarantees or profitability claims are made. [Add actual target/toolchain, data and results only after validation.]

## Demo storyboard (2:35)
0:00–0:20: explain problem — low average latency alone does not establish predictable behavior or correct risk decisions.
0:20–0:50: show QNX terminal, target version, run native tests and replay.
0:50–1:20: show accepted order and intentional rejection (quantity/spread/position) with audit rows.
1:20–1:55: open generated report, measured p95/p99/max and budget misses; describe interval and provenance.
1:55–2:20: compare direct/native on same target if validated; mention IPC isolation at thread level (not fault isolation).
2:20–2:35: explain reproducibility, open repo and limitations.

Judging alignment: working QNX IPC (implementation), clear offline report (design), specific testable financial order-path problem (impact), native messaging for a nontraditional workload (innovation). AI not required. No claim of winning probability.
