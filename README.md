# XAUUSDm M1 data (Exness)

1-minute XAUUSD bars from Exness (`XAUUSDm`, Standard account).

- **Period:** 2017-04-27 10:53 → 2026-11-19 15:46 (UTC)
- **Rows:** 3,374,081 (3,371,512 Exness + 2,569 filled, see below)
- **Files:** `data/XAUUSDm_M1_<year>.csv.gz` — one gzip CSV per year (GitHub's 100 MB per-file limit)

Earlier rows in the original export (2014-01 → 2017-04) were D1/H1 bars, not M1, and were removed.

## Columns

| column | meaning |
|---|---|
| `time_utc` | bar open time, UTC |
| `open`, `high`, `low`, `close` | price, 3 decimals |
| `tick_volume` | ticks in the bar |
| `spread_points` | spread in points (1 point = $0.001; 240 = $0.24) |

## Load

```python
from load_data import load
df = load()            # all years
df = load(2024, 2026)  # selected years
```

Or read directly from GitHub without cloning:

```python
import pandas as pd
url = "https://raw.githubusercontent.com/<user>/<repo>/main/data/XAUUSDm_M1_2025.csv.gz"
df = pd.read_csv(url, parse_dates=["time_utc"])
```

## Data check (2026-11-19)

- Every value matches the original export exactly; no duplicates, no NaN, no invalid OHLC, all timestamps on whole minutes.
- Coverage ≈ 97–99% of trading minutes per full year.
- Gaps are almost all normal closures: weekends, daily ~1h break, Christmas/New Year, Good Friday, US holiday early closes.
- **Filled:** the Exness hole 2018-01-31 14:10 → 2018-02-02 12:58 was filled with 2,569 bars built from Dukascopy bid ticks
  ([FX-Data/FX-Data-XAUUSD-DS](https://github.com/FX-Data/FX-Data-XAUUSD-DS), branch `XAUUSD-2018`).
  Time alignment checked (both UTC); price offset vs Exness on 722 overlapping bars = −$0.003 (median abs. deviation $0.02).
  `tick_volume` scaled by the Exness/Dukascopy ratio (0.41); `spread_points` set to the local Exness median (191).
  Every filled bar is listed in `data/filled_bars.csv` — drop those timestamps if you want pure Exness data.
  Inside that window 00:00–00:59 UTC on 2018-02-01 and 2018-02-02 are still missing (not in the Dukascopy source either).
- Still missing, no free source found: 2018-08-27 02:29–05:32 and 09:33–10:55, 2018-09-03 09:38–11:02.
- Not real holes: 2022-02-08 23:46 → 02-09 01:03 is also missing in an independent source; 2018-09-20, 2025-04-24 and 2026-04-01
  are the daily break opening 15–20 min late (another source shows almost no trading then).
- `spread_points = 0` on 5,060 bars (mostly 2017 and 2019) — treat as missing.
- 2026 spread is nearly constant at 240 points — likely a recorded/fixed value, not live spread.
