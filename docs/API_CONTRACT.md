# Frozen contract v1

## Input CSV
`ts_ms,bid_ticks,ask_ticks` exactly, UTF-8 without BOM, comma-separated integer fields, no quoted fields. Relative nonnegative milliseconds from first quote; nondecreasing timestamps. 0 < bid <= ask <= 1,000,000,000. Single instrument. `ticks` means integer price units, not exchange ticks necessarily: scale=100 means 100.25 -> 10025. MT5 converter requires explicit scale and does not invent missing quotes (uses last observed quotes once both available). Timestamp is relative, not UTC; input must be chronological with no ambiguous DST transition. Do not pass OHLC as ticks.

## Output CSV (fixed order)
`platform,mode,source,run,order_id,ts_ms,side,qty,bid_ticks,ask_ticks,result,fill_ticks,position,latency_ns,budget_us,deadline_miss`
Platform QNX/Linux/Windows/Other; mode direct/native; source synthetic/historical (operator-declared, document provenance); run starts 1; order_id unique in run file; BUY/SELL; qty positive integer; result FILLED/INVALID/SPREAD/QUANTITY/NOTIONAL/POSITION; fill_ticks 0 on reject; signed position after decision; latency_ns nonnegative; budget_us positive; deadline_miss 0 or 1. Rows chronological in replay order, timestamps reset per repeat. No mixing reports. `source=historical` refers only to quotes, not real executed orders.

## Limits and behavior
Default illustrative test settings: max order 10 units, abs position 20 units, max spread 10 price units, max notional 2,000,000 price-units*quantity (not USD). Adapt limits consciously to actual instrument/scale; currently constructor defaults, not CLI. Risk check priority invalid -> spread -> quantity -> notional -> position. No partial fills or duplicate-ID handling. Execution at current quote, no liquidity/slippage model. Rejected order leaves state intact. All arithmetic bounded by max_price and max_quantity. No settlement/PnL.

## Timing
Steady clock around synchronous `Transport::submit`. Native request/reply includes scheduling and risk calculation; direct includes call and risk calculation. Excludes input parsing, constructing order, storing audit, file output, external network/exchange. Clock resolution/platform/VM affects precision. Nearest-rank pXX; report all attempts including warm-up (no hidden deletion). Budget miss after processing is not enforcement. Replay repeated at max speed, no original-time delays. No claim of worst-case bound.

## Integration & Benchmark Contract
Person 2 must not require new CSV columns. Use `data/sample_ticks.csv` (synthetic) or generated host CSVs while Person 1 sets up QNX and real MT5 data. Native `Order`/`Result` are internal same-binary structs, not a public network protocol. Use current CLI exactly; no REST API.

### Minimal Benchmark Input/Output Contract
- **Input**: Any valid v1 tick CSV (`ts_ms,bid_ticks,ask_ticks`), repeat count, budget (`budget_us`), and source tag (`synthetic|historical`).
- **Output**: Unmodified v1 event CSVs per mode (`direct.csv`, `native.csv`), validated by `tools/verify_run.py` and rendered by `tools/report.py` (with optional comparison/summary outputs derived solely from v1 CSVs).
- **QNX Target Benchmark Access**: Person 1 provides Person 2 either (a) SSH/SCP access to the running QNX 8.0 x86_64 QEMU target (host/port and writable directory with `tradert`, `engine_test`, and input CSVs) to run benchmarks directly, or (b) executes Person 2's reproducible benchmark command list on the QNX target and returns the unmodified `direct.csv` and `native.csv` outputs with SHA-256 checksums and `uname -a`.
