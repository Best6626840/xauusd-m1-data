# XAUUSDm M1 data (Exness)

1-minute XAUUSD bars from Exness (`XAUUSDm`, Standard account), with Exness data holes filled from Dukascopy-format data.

- **Period:** 2017-04-27 10:53 → 2026-11-19 15:46 (UTC)
- **Rows:** 3,374,943 = 3,371,512 Exness + 3,431 filled bars
- **Files:** `data/XAUUSDm_M1_<year>.csv.gz` — one gzip CSV per year (GitHub's 100 MB per-file limit)
- **Filled-bar log:** `data/filled_bars.csv` — every filled bar with its source; drop those timestamps for pure Exness data

Earlier rows in the original export (2014-01 → 2017-04) were D1/H1 bars, not M1, and were removed.

## Columns

| column | meaning |
|---|---|
| `time_utc` | bar open time, UTC |
| `open`, `high`, `low`, `close` | bid price, 3 decimals |
| `tick_volume` | ticks in the bar |
| `spread_points` | spread in points (1 point = $0.001; 240 = $0.24) |

## Load

```python
from load_data import load
BASE = "https://raw.githubusercontent.com/Best6626840/xauusd-m1-data/main/data"
df = load(base=BASE)              # all years
df = load(2024, 2026, base=BASE)  # selected years
```

Or read one year directly:

```python
import pandas as pd
url = "https://raw.githubusercontent.com/Best6626840/xauusd-m1-data/main/data/XAUUSDm_M1_2025.csv.gz"
df = pd.read_csv(url, parse_dates=["time_utc"])
```

Exclude filled bars:

```python
filled = pd.read_csv(BASE + "/filled_bars.csv", parse_dates=["time_utc"]).time_utc
df = df[~df.index.isin(filled)]
```

## Data check (2026-11-19)

- Exness values match the original export exactly; no duplicates, no NaN, no invalid OHLC, all timestamps on whole minutes.
- Coverage ≈ 97–99% of trading minutes per full year. Remaining gaps are normal closures (weekends, daily ~1h break,
  Christmas/New Year, Good Friday, US holiday early closes) and 1–9 minute no-tick minutes.

### Filled holes

Only holes *inside* Exness trading hours were filled (minutes where Exness was closed but other feeds traded were left out).
For each hole, price was shifted by the median Exness−source close difference over ±6 h of overlapping bars;
`tick_volume` scaled by the local Exness/source ratio; `spread_points` = local Exness median.

| Exness hole (UTC) | bars | source |
|---|---|---|
| 2018-01-31 14:10 → 2018-02-02 12:58 | 2,569 | Dukascopy ticks, [FX-Data/FX-Data-XAUUSD-DS](https://github.com/FX-Data/FX-Data-XAUUSD-DS) |
| 2018-02-01 00:00–00:59, 2018-02-02 00:00–00:59 | 120 | [Dypoi/XAUUSD_Dataset](https://github.com/Dypoi/XAUUSD_Dataset) |
| 2018-08-16, 08-27 (×2), 09-03, 09-20, 10-29, 11-13 (×2), 11-14 | 464 | Dypoi |
| 2021-11-26 (4 holes), 2022-02-08/09, 2022-07-20, 2023-11-22 | 162 | Dypoi |
| 2025-01-03, 2025-04-14, 2025-11-28 | 116 | Dypoi |

Checks: the two sources agree with each other on the 2018-01-31 window (median |diff| $0.003);
Dypoi vs Exness 1-min returns correlation 0.985 in 2018, median offset typically $0.00–0.22.
2025-11-28 (CME outage day) fits less tightly (median abs. deviation $0.30) and has 8 minutes still missing.

### Other notes

- `spread_points = 0` on 5,060 bars (mostly 2017 and 2019) — treat as missing.
- 2026 spread is nearly constant at 240 points — likely a recorded/fixed value, not live spread.
