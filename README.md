# XAUUSDm M1 data (Exness + Dukascopy backfill)

1-minute XAUUSD bid bars. Exness (`XAUUSDm`, Standard account) from 2017-04-27 10:53 UTC,
backfilled from 2011-01-14 with Dukascopy (plus a second feed for hours Dukascopy lacks), and Exness holes filled from Dukascopy.
M1 only — resample to any higher timeframe.

- **Period:** 2011-01-14 00:00 → 2026-11-19 15:46 (UTC)
- **Rows:** 5,578,580 = 3,371,512 Exness + 2,207,068 backfill/fill (≈ 350k bars per full year, every year)
- **Files:** `data/XAUUSDm_M1_<year>.csv.gz` — one gzip CSV per year, 2011–2026
- **Source log:** `data/filled_bars.csv.gz` — `time_utc, source` for every non-Exness bar. Any bar not listed is Exness.

## Columns

| column | meaning |
|---|---|
| `time_utc` | bar open time, UTC |
| `open`, `high`, `low`, `close` | bid price, 3 decimals |
| `tick_volume` | ticks in the bar (non-Exness bars: scaled to Exness level) |
| `spread_points` | spread in points (1 point = $0.001; 240 = $0.24) |

## Load

```python
from load_data import load
BASE = "https://raw.githubusercontent.com/Best6626840/xauusd-m1-data/main/data"
df = load(base=BASE)              # all years 2011-2026
df = load(2024, 2026, base=BASE)  # selected years
m15 = df.resample("15min").agg({"open":"first","high":"max","low":"min","close":"last",
                                "tick_volume":"sum","spread_points":"mean"}).dropna()
```

Keep Exness bars only:

```python
src = pd.read_csv(BASE + "/filled_bars.csv.gz", parse_dates=["time_utc"])
df = df[~df.index.isin(src.time_utc)]
```

## Sources

| source code | what | bars | used for |
|---|---|---|---|
| (not in log) | Exness `XAUUSDm` export | 3,371,512 | 2017-04-27 10:53 → 2026-11-19 |
| `dukascopy_fxdata_ticks` | Dukascopy bid ticks → M1, [FX-Data/FX-Data-XAUUSD-DS](https://github.com/FX-Data/FX-Data-XAUUSD-DS) | 1,795,949 | 2011-05 → 2016-08 backfill; 2018-01-31 → 02-02 hole |
| `dukascopy_dypoi_m1` | Dukascopy M1 bid, [Dypoi/XAUUSD_Dataset](https://github.com/Dypoi/XAUUSD_Dataset) | 230,476 | 2016-09 → 2017-04-27 10:52; other Exness holes |
| `parshant_m1` | M1 from [parshant65-lang 2010–2014](https://github.com/parshant65-lang/Gold-XAUUSD-1m-2010-2014-Historical-Data) / [2015–2019](https://github.com/parshant65-lang/Gold-XAUUSD-1m-2015-2019-Historical-Data) | 180,643 | 2011-01-14 → 2011-05-10, and every UTC hour Dukascopy lacks (00:00–00:59 daily) up to 2016-08 |

## How the 2011 → 2017-04 backfill was made

- **Dukascopy is primary.** FX-Data has no 00:00–00:59 UTC file on any day; those hours (and Jan–May 2011, before FX-Data starts)
  come from `parshant_m1`.
- **parshant time fix:** its `datetime_utc` is really MT server time (GMT+2 / GMT+3 on EU summer time). Converted to UTC with the
  EU DST rule — this was verified against Dukascopy (US rule failed in March/October; EU rule: monthly 1-min return correlation median 0.98).
- **parshant quality gate (per day):** kept only days with ≥ 300 bars and, where Dukascopy overlaps, median abs. deviation ≤ $0.25.
  32 thin days dropped (e.g. 2011-01-03 → 01-13, 2012-03-06 → 03-22). Each day's prices shifted by that day's median
  parshant−Dukascopy difference (nearest good days if no overlap). Typical day: offset $0.02–0.10, MAD $0.01–0.05.
- **Exness level:** Dukascopy bid + (−$0.006), the median Exness−Dukascopy difference in May 2017 (MAD $0.03).
- **Session:** bars removed when Exness is closed — Mon–Thu 17:00–18:00 New York (daily break), Friday ≥ 17:00 NY to Sunday 18:00 NY,
  Good Friday, Dec 25, Jan 1, and US holiday early closes after 13:30 NY.
- **tick_volume:** scaled to Exness level (Exness/Dukascopy ticks ratio from May 2017; parshant volume → Dukascopy ticks per year).
- **spread_points:** no Exness spread exists before 2017-04, so each bar gets the Exness median for its UTC hour in May–Jun 2017 (229–276).
- **Checks:** no duplicates / NaN / invalid OHLC; every UTC trading hour populated in every year; price at source switches
  continuous (median |open − prev close| $0.03 vs $0.015 within one source); 1-minute moves > 1% all match known news
  (NFP, FOMC, 2013-04-15 crash, 2015-07-20 flash crash).
- **Remaining small gaps:** 2011-01-14 starts mid-day; 2011-04-19/20/21/25/26 and 2011-05-10 00:00–08:59 are thin or empty
  (neither source has them).

## Exness hole filling (2017-04-27 onward)

Only holes inside Exness trading hours were filled; price shifted by the local median Exness−Dukascopy difference (±6 h),
`tick_volume` scaled by the local ratio, `spread_points` = local Exness median.
Filled: 2018-01-31 → 02-02 (~47 h), plus 22 shorter holes (10–182 min) in 2018, 2021, 2022, 2023 and 2025.
2025-11-28 (CME outage day) fits less tightly (median abs. deviation $0.30) and has 8 minutes still missing.

## Other notes

- `spread_points = 0` on 5,060 Exness bars (mostly 2017 and 2019) — treat as missing.
- 2026 Exness spread is nearly constant at 240 points — likely a recorded/fixed value, not live spread.
- `tick_volume` before 2017-04 is a scaled estimate; compare volume across eras with care.

## Exness tick-built M1 (`data_exness/`, work in progress)

Built by `.github/workflows/exness-ticks.yml` + `scripts/exness_ticks_to_m1.py` from Exness public tick history
(`https://ticks.ex2archive.com/ticks/XAUUSDm/YYYY/MM/Exness_XAUUSDm_YYYY_MM.zip`).
Files: `data_exness/<year>/XAUUSDm_M1_<year>_<mm>.csv.gz` — `time_utc, open, high, low, close` (bid),
`tick_volume` (ticks per minute), `spread_avg, spread_min, spread_max` (points, 1 point = $0.001).
Per-month checks are logged in `data_exness/build_log.jsonl`. Kept separate from `data/` until validated.
Run from the Actions tab: mode `probe` (which months exist) or `build` (month range). Scheduled monthly on the 3rd.

## 2011 → 2015-08-09: simulated Exness from Dukascopy (`data_dukascopy_adj/`)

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
