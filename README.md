# XAUUSDm M1 data (Exness)

1-minute XAUUSD **bid** bars for Exness `XAUUSDm` (Standard account), UTC. M1 only: resample to any higher timeframe.

| period | source | how |
|---|---|---|
| 2015-08-10 → latest full month | `exness` | built from Exness public tick history (`ticks.ex2archive.com`), real bid/ask |
| 2011-01-02 → 2015-08-09 | `simulated` | Dukascopy M1 calibrated to Exness (price offset, trading hours, holidays, spread, tick_volume) |

- **Files:** `data/XAUUSDm_M1_<year>.csv.gz`, one gzip CSV per year (2011 to 2026)
- **Rows (2026-12-03):** 5,604,392 = 3,966,952 exness + 1,637,440 simulated (~350k per full year)
- **Updates:** workflow "Exness ticks -> M1" runs on the 3rd of each month, adds the previous month and rebuilds `data/`
- `data/filled_bars.csv.gz` lists every simulated bar (`time_utc, source`) for older scripts; prefer the `source` column

## Columns

| column | meaning |
|---|---|
| `time_utc` | bar open time, UTC (Thai time = UTC+7) |
| `open`, `high`, `low`, `close` | bid price, 3 decimals |
| `tick_volume` | ticks in the minute (simulated: mapped to the Exness distribution) |
| `spread_points` | **minimum** spread in the minute, points (1 point = $0.001). Same meaning as the MT5 bar spread (matched 100% on 2024-01) |
| `spread_avg`, `spread_max` | average / maximum spread in the minute, points |
| `source` | `exness` (real) or `simulated` |

## Load

```python
from load_data import load
BASE = "https://raw.githubusercontent.com/Best6626840/xauusd-m1-data/main/data"
df = load(base=BASE)                       # all years
df = load(2024, 2026, base=BASE)           # selected years
df = load(base=BASE, source="exness")      # real Exness only
m15 = df.resample("15min").agg({"open":"first","high":"max","low":"min","close":"last",
                                "tick_volume":"sum","spread_points":"min","spread_avg":"mean"}).dropna()
```

## Backtesting notes

- Judge results on `exness` bars (2015-08-10 onward); use `simulated` (2011 to 2015-08-09) as a robustness check only.
- Prices are bid: add the spread on buy entries and sell exits. `spread_avg` is the realistic cost; `spread_points` is optimistic.
- Simulated spreads sit at Exness 2015–16 levels. Exness's real 2011–2015 spreads are unknown, so they are an estimate.
- Exness tick-built bars vs the old MT5 export (`data_legacy/`): same bars and spreads, but in 2021+ about 30–40% of closes differ
  by a few cents (median 0, p90 $0.05, p99 $0.16, no bias). Likely minute-boundary tick assignment. Exness has reopened 1 hour
  earlier on US holidays since 2023.
- M1 cannot show the order of prices inside a minute: if SL and TP are both hit in one bar, count SL.

## Build details

### Exness tick-built M1 (`data_exness/`)

Built by `.github/workflows/exness-ticks.yml` + `scripts/exness_ticks_to_m1.py` from Exness public tick history
(`https://ticks.ex2archive.com/ticks/XAUUSDm/YYYY/MM/Exness_XAUUSDm_YYYY_MM.zip`).
Files: `data_exness/<year>/XAUUSDm_M1_<year>_<mm>.csv.gz` — `time_utc, open, high, low, close` (bid),
`tick_volume` (ticks per minute), `spread_avg, spread_min, spread_max` (points, 1 point = $0.001).
Per-month checks are logged in `data_exness/build_log.jsonl`. Merged into `data/` by `scripts/merge_dataset.py`.
Run from the Actions tab: mode `probe` (which months exist) or `build` (month range). Scheduled monthly on the 3rd.

### 2011 → 2015-08-09: simulated Exness from Dukascopy (`data_dukascopy_adj/`)

Exness tick history starts 2015-08-10, so earlier bars are **simulated Exness**, built from Dukascopy
(`.github/workflows/dukascopy-calibrated.yml`, `scripts/dukascopy_m1_bidask_to_raw.py`, `scripts/calibrate_dukascopy.py`).
- `data_dukascopy_raw/` — Dukascopy M1 2011–2016, unadjusted. Source: Dukascopy M1 BID+ASK candles mirrored at
  github.com/tradesensedev/dukascopy-data (Dukascopy's tick feed returns 503 to GitHub runners).
  BID OHLC is exact; `spread_*` are proxies from ask−bid at O/H/L/C; `tick_volume` is a proxy (traded volume × 1e5).
- `data_dukascopy_adj/` — bars before 2015-08-10 adjusted to Exness using the 2015-08..2016-12 overlap:
  minutes Exness does not trade removed, constant price offset, spread and tick_volume quantile-mapped per UTC hour.
- Validation (fit 2015-08..2016-06, scored on held-out 2016-07..2016-12 vs real Exness): close |diff| median
  0.105 → 0.036 $, hourly spread error 211 → 70 pts, tick_volume median 3930 → 55 (Exness 52).
  Exness raised its spread in 2016-07 (≈430 → 485 pts), which no Dukascopy-based model can foresee:
  2011–2015 spreads sit at Exness 2015–16 levels and are estimates. Full report: `data_dukascopy_adj/calibration_report.md`.
- Backtests: judge on 2015-08+ (real Exness); use 2011–2015-07 as a robustness check only.

### Merge (`scripts/merge_dataset.py`)

Combines `data_exness/` and `data_dukascopy_adj/` into `data/`. Simulated bars also get the Exness holiday calendar seen in 2015–2019:
Good Friday, Dec 25, Jan 1 (and Monday substitutes) closed until 23:00 UTC; US holidays no bars 13:30–18:00 New York;
day after Thanksgiving closed after 13:45 NY; Dec 24 after 12:15 NY. 2,943 simulated bars removed.

Old dataset (MT5 export + Dukascopy/parshant backfill): `data_legacy/`.

## Other markets for the PortV41 EA (`markets/`)

M1 **bid** bars, UTC, same columns as `data/`: `markets/<SYM>/<SYM>_M1_<year>.csv.gz`, one `meta.json` per market
(digits, point, checks and tick count per month).

| symbol | point | `source=exness` (real ticks) from | `source=dukascopy` from |
|---|---|---|---|
| XAGUSDm | 0.001 | 2015-08-10 | 2010-01 |
| EURUSDm | 0.00001 | 2015-08-10 | 2010-01 |
| EURJPYm, GBPJPYm | 0.001 | 2015-08-10 | 2010-01 |
| US500m, USTECm | 0.01 | 2019-08-04 | 2011-09-19 |
| JP225m | 0.1 | 2019-08-04 | 2011-09-19 |

- Built by `.github/workflows/portfolio-m1.yml` + `scripts/portfolio_m1.py`, run by hand from the Actions tab (no schedule).
- `spread_*` are in points of that market: price units = `spread_avg * point`.
- `dukascopy` bars are real Dukascopy prices, **not** adjusted to Exness: spreads are tighter, `tick_volume` is 0. Use them as a robustness check.
  The indices have a hole 2013-02-22 to 2013-05-22.
- `markets/XAUUSDm/XAUUSDm_M1_<year>_<month>.csv.gz` is gold for the running month only; use `data/` for everything before.
