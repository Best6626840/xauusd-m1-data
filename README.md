# XAUUSDm M1 data (Exness)

1-minute XAUUSD bars from Exness (`XAUUSDm`, Standard account).

- **Period:** 2017-04-27 10:53 → 2026-11-19 15:46 (UTC)
- **Rows:** 3,371,512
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

## Notes

- Gaps are market closures (weekends, Christmas/New Year, Good Friday, US holiday early closes).
- 2026 spread is nearly constant at 240 points — likely a recorded/fixed value, not live spread.
