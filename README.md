# XAUUSDm M1 data (Exness + Dukascopy backfill)

1-minute XAUUSD bid bars. Exness (`XAUUSDm`, Standard account) from 2017-04-27 10:53 UTC,
backfilled with Dukascopy data from 2016-01-03, and Exness data holes filled from Dukascopy.

- **Period:** 2016-01-03 23:00 → 2026-11-19 15:46 (UTC)
- **Rows:** 3,830,747 = 3,371,512 Exness + 459,235 Dukascopy
- **Files:** `data/XAUUSDm_M1_<year>.csv.gz` — one gzip CSV per year (GitHub's 100 MB per-file limit)
- **Source log:** `data/filled_bars.csv.gz` — `time_utc, source` for every non-Exness bar. Any bar not listed is Exness.

## Columns

| column | meaning |
|---|---|
| `time_utc` | bar open time, UTC |
| `open`, `high`, `low`, `close` | bid price, 3 decimals |
| `tick_volume` | ticks in the bar (Dukascopy bars: scaled to Exness level) |
| `spread_points` | spread in points (1 point = $0.001; 240 = $0.24) |

## Load

```python
from load_data import load
BASE = "https://raw.githubusercontent.com/Best6626840/xauusd-m1-data/main/data"
df = load(base=BASE)              # all years 2016-2026
df = load(2024, 2026, base=BASE)  # selected years
```

Or read one year directly:

```python
import pandas as pd
url = "https://raw.githubusercontent.com/Best6626840/xauusd-m1-data/main/data/XAUUSDm_M1_2025.csv.gz"
df = pd.read_csv(url, parse_dates=["time_utc"])
```

Keep Exness bars only:

```python
src = pd.read_csv(BASE + "/filled_bars.csv.gz", parse_dates=["time_utc"])
df = df[~df.index.isin(src.time_utc)]
```

## Sources

| source code | what | used for |
|---|---|---|
| (not in log) | Exness `XAUUSDm` export | 2017-04-27 10:53 → 2026-11-19 |
| `dukascopy_fxdata_ticks` | Dukascopy bid ticks → M1, [FX-Data/FX-Data-XAUUSD-DS](https://github.com/FX-Data/FX-Data-XAUUSD-DS) | 2016-01 → 2016-08 backfill; 2018-01-31 → 02-02 hole |
| `dukascopy_dypoi_m1` | Dukascopy M1 bid, [Dypoi/XAUUSD_Dataset](https://github.com/Dypoi/XAUUSD_Dataset) | 2016-09 → 2017-04-27 10:52 backfill; other Exness holes |

The two Dukascopy sources match each other exactly (Sep 2016 overlap: offset 0.000, return correlation 1.000).

## How the 2016 → 2017-04 backfill was made

- **Price:** Dukascopy bid + (−$0.006), the median Exness−Dukascopy close difference in May 2017 (median abs. deviation $0.03).
- **Session:** bars removed when Exness is closed — Mon–Thu 17:00–18:00 New York (daily break), Friday ≥ 17:00 NY
  to Sunday 18:00 NY, Good Friday, and US holiday early closes after 13:30 NY.
- **tick_volume:** scaled by the Exness/Dukascopy ratio measured in May 2017.
- **spread_points:** no Exness spread exists before 2017-04, so each bar gets the Exness median for its UTC hour in May–Jun 2017 (229–276).
- **Known gap:** 2016-01 → 2016-08 has **no 00:00–00:59 UTC bars on any day** (that hour is missing from the FX-Data tick source).
  From 2016-09 onward every trading hour is present.

## Exness hole filling (2017-04-27 onward)

Only holes inside Exness trading hours were filled; price shifted by the local median Exness−Dukascopy difference (±6 h),
`tick_volume` scaled by the local ratio, `spread_points` = local Exness median.
Filled: 2018-01-31 → 02-02 (~47 h), plus 22 shorter holes (10–182 min) in 2018, 2021, 2022, 2023 and 2025.
2025-11-28 (CME outage day) fits less tightly (median abs. deviation $0.30) and has 8 minutes still missing.

## Other notes

- `spread_points = 0` on 5,060 Exness bars (mostly 2017 and 2019) — treat as missing.
- 2026 Exness spread is nearly constant at 240 points — likely a recorded/fixed value, not live spread.
