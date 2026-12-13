# Data Provenance & Scaling Compatibility

## 1. Included Synthetic Fixture (Active for Host & Person 2 Benchmarks)
| File | Type | Symbol | Ticks | Time Span | Scale | SHA-256 | Notes |
|---|---|---|---|---|---|---|---|
| `data/sample_ticks.csv` | **Synthetic** (not real market data) | `SYNTHETIC` | 16 | `0`–`15 ms` | `100` (illustrative) | Verify via `sha256sum data/sample_ticks.csv` | Hand-authored MIT fixture; includes deliberate wide spread at `ts_ms=6` (`10006/10025`, spread `19`) to exercise `SPREAD` rejection. |

## 2. Real Historical MT5 Tick Data (Pending MT5 Terminal Authorization)
- **Status**: MetaTrader 5 (`C:\Program Files\MetaTrader 5`) and the `MetaTrader5` Python package are installed locally, but `mt5.initialize()` returned `(-6, 'Terminal: Authorization failed')`. No real historical market data is fabricated or committed.
- **How to export & normalize (~100,000 NASDAQ ticks, e.g. `US100.cash`)**:
  1. Sign in to MetaTrader 5, open *Market Watch → Symbols → Ticks*, select the NASDAQ symbol (e.g. `US100.cash`), request ~100,000 ticks, and export to `data/private/mt5_us100_ticks.csv` (gitignored).
  2. Convert to frozen v1 CSV format:
     ```sh
     python3 tools/import_mt5.py data/private/mt5_us100_ticks.csv data/private/us100_ticks.csv --scale 10 --limit 100000
     sha256sum data/private/us100_ticks.csv
     ```
  3. Record symbol, date range, broker/source, permission, tick count, scale, and SHA-256 in `docs/QNX_EVIDENCE.md`. Never commit credentials or unpermitted broker data.

## 3. Price Scaling vs. Default Risk Limits (NASDAQ ~20,000–25,000)
Default frozen v1 limits: `max_order = 10`, `max_position = 20`, `max_spread = 10`, `max_notional = 2,000,000` (price-units × qty). Replay generates `qty = 5` (normal) and `qty = 50` (intentional `QUANTITY` reject).

| `--scale` | Example `21,500.25` in ticks | `qty=5` Notional | Compatible with default `max_notional=2,000,000`? | Notes |
|---|---|---|---|---|
| `100` (0.01) | `2,150,025` | `10,750,125` | **No** (100% `NOTIONAL` rejects) | Exceeds default `max_notional` on every tick. |
| `10` (0.1) | `215,002` | `1,075,010` | **Yes** (if quote precision is 0.1) | Spread `<= 1.0` pt (`<= 10` ticks) fills; wider spreads trigger `SPREAD`. |
| `1` (1.0) | `21,500` | `107,500` | **Yes** (if integer points) | All normal fills pass notional; requires integer prices in input. |
