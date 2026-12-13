# Data Provenance & Scaling Policy

## 1. Included Synthetic Fixture (Active for Host & Person 2 Benchmarks)
| File | Type | Symbol | Ticks | Time Span | Scale | SHA-256 | Notes |
|---|---|---|---|---|---|---|---|
| `data/sample_ticks.csv` | **Synthetic** (not real market data) | `SYNTHETIC` | 16 | `0`–`15 ms` | `100` (illustrative) | `847da841aeebd3cddb747ec34cfa74f3ee4c4fe7884d8937edfed54e6dfaf619` | Hand-authored MIT fixture; includes deliberate wide spread at `ts_ms=6` (`10006/10025`, spread `19`) to exercise `SPREAD` rejection. |

## 2. Real Historical MT5 Tick Data (Acquired & Validated Locally in `data/private/`)
- **Status**: Verified via MetaTrader 5 terminal (`build 6410`, `FTMO-Demo`, `trade_allowed=False`) using read-only `COPY_TICKS_INFO` bid/ask retrieval (no trades executed, no credentials or account IDs committed).
- **Dataset Provenance** (stored locally in gitignored `data/private/`; do not commit broker feeds without explicit redistribution rights):
  - **Raw export**: `data/private/mt5_us100_ticks.csv` (100,000 MT5 `DATE/TIME/BID/ASK` quote rows)
  - **Normalized v1 CSV**: `data/private/us100_ticks.csv`
  - **Symbol / Instrument**: `US100.cash` (NASDAQ 100 Index, Spot CFD)
  - **Source**: MetaTrader 5 `FTMO-Demo` feed (demo broker quotes, `source=historical` in TradeRT CLI)
  - **UTC Window**: `2026-12-11T19:43:37.211Z` → `2026-12-11T23:49:59.480Z` (`14,782,269 ms` relative span)
  - **Precision & Scale**: `digits=2`, `point=0.01`, normalized with exact `--scale 100` (zero rounding)
  - **Validated Stats**: `100,000` ticks, strictly nondecreasing `ts_ms`, zero crossed quotes; `bid_ticks` min `2,623,923` (`26,239.23`), `ask_ticks` max `2,645,988` (`26,459.88`); spread min/p50 `145`, p90 `193`, p95/p99 `213`, max `335` ticks (`9,512` ticks > `200`)
  - **Normalized SHA-256**: `969367536104c52ed3d9bf1d99164c3a83549fb70518ff7992422fc40299c88d`
- **Normalization command**:
  ```sh
  python tools/import_mt5.py data/private/mt5_us100_ticks.csv data/private/us100_ticks.csv --scale 100 --limit 100000
  ```
- **Redistribution & Handoff**: `data/private/` is gitignored per `NFR-02`. Share `data/private/us100_ticks.csv` with Person 2 out-of-band alongside its SHA-256 checksum; never commit broker credentials, account IDs, or unpermitted market data.

## 3. Price Scaling & Risk-Limit Policy (No Price Rounding)
- **Rule**: `--scale` MUST equal `10^digits` of the instrument's actual quote precision (`--scale 100` for `US100.cash` `0.01` precision). **Never** lower `--scale` or round prices to fit default risk limits; `tools/import_mt5.py` strictly rejects non-integral scaled prices.
- **Default Synthetic Limits Preserved**: Omitting limit flags runs `tradert` with the frozen defaults (`max_order=10`, `max_position=20`, `max_spread=10`, `max_notional=2,000,000`), keeping `data/sample_ticks.csv`, `scripts/verify_host.py`, and `tools/verify_run.py` 100% backward-compatible.
- **NASDAQ (`US100.cash`, `scale=100`) Risk-Limit Compatibility**:
  - At `26,239.23`–`26,459.88` (`2,623,923`–`2,645,988` ticks) with `qty=5`, spreads (`145`–`335`) exceed default `max_spread=10` and notionals (`13,119,615`–`13,229,940`) exceed default `max_notional=2,000,000`.
  - `tradert` supports optional backward-compatible CLI limit overrides (`--max-order`, `--max-position`, `--max-spread`, `--max-notional`) without altering positional v1 CLI arguments or v1 CSV columns.
  - **Validated `US100.cash` Profile** (`--max-spread 200 --max-notional 13200000`, keeping `max_order=10`, `max_position=20`): exercises all five valid-order outcomes across the 100,000-tick replay (`FILLED` 44,415, `NOTIONAL` 27,277, `QUANTITY` 11,312, `SPREAD` 9,512, `POSITION` 7,484).
  - **Person 2 Coordination**: `tools/verify_run.py` currently validates default limits; Person 2 can add matching optional `--max-order`/`--max-position`/`--max-spread`/`--max-notional` arguments to `tools/verify_run.py` and `tools/benchmark.py` on `feat/benchmark-dashboard`.
