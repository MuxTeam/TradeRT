# Data Provenance & Scaling Policy

## 1. Included Synthetic Fixture (Active for Host & Person 2 Benchmarks)
| File | Type | Symbol | Ticks | Time Span | Scale | SHA-256 | Notes |
|---|---|---|---|---|---|---|---|
| `data/sample_ticks.csv` | **Synthetic** (not real market data) | `SYNTHETIC` | 16 | `0`–`15 ms` | `100` (illustrative) | `847da841aeebd3cddb747ec34cfa74f3ee4c4fe7884d8937edfed54e6dfaf619` | Hand-authored MIT fixture; includes deliberate wide spread at `ts_ms=6` (`10006/10025`, spread `19`) to exercise `SPREAD` rejection. |

## 2. Real Historical MT5 Tick Data (Blocked on MT5 Authorization)
- **Status**: `terminal64` is running, but `MetaTrader5.initialize()` returned `(-6, 'Terminal: Authorization failed')`. No historical market data is fabricated or committed.
- **Required manual step**: Sign in to a broker/demo account in MetaTrader 5 (and enable *Tools → Options → Expert Advisors → Allow algorithmic trading* for Python API access, OR export ticks manually via *Market Watch → Symbols → Ticks → Export Ticks* into `data/private/mt5_us100_ticks.csv`).
- **Normalization command** (match `--scale` to `10^digits`, e.g. `100` for 2-decimal quotes):
  ```sh
  python3 tools/import_mt5.py data/private/mt5_us100_ticks.csv data/private/us100_ticks.csv --scale 100 --limit 100000
  sha256sum data/private/us100_ticks.csv
  ```
- **Provenance & Redistribution**: Record symbol, broker/source, date range, timezone, tick count, exact scale, SHA-256 checksum, and redistribution rights before committing or sharing. Never commit broker credentials, account IDs, or unpermitted market data.

## 3. Price Scaling & Risk-Limit Policy (No Price Rounding)
- **Rule**: `--scale` MUST equal `10^digits` of the instrument's actual quote precision (e.g., `--scale 100` for `0.01` precision). **Never** lower `--scale` or round prices to fit default risk limits; `tools/import_mt5.py` strictly rejects non-integral scaled prices.
- **NASDAQ (`US100.cash` ~20,000–25,000, `digits=2`, `--scale 100`) vs. Default Limits**:
  - At `21,500.25` (`2,150,025` ticks) and `qty = 5`, notional is `10,750,125` price-units, which exceeds the frozen synthetic default `max_notional = 2,000,000` (and typical spreads > `0.10` points exceed `max_spread = 10`).
  - Therefore, replaying real NASDAQ ticks with meaningful fill/reject behavior requires an **instrument-specific risk limit configuration** coordinated with Person 2 (so `tools/verify_run.py` matches the active limits), while preserving default synthetic tests and the frozen CSV v1 contract.
