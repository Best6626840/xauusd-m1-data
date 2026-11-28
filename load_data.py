"""Load XAUUSDm M1 data (Exness) from this repo, locally or straight from GitHub.

Usage:
    from load_data import load
    df = load()                      # all years, from local ./data
    df = load(2024, 2026)            # 2024..2026 inclusive
    df = load(base="https://raw.githubusercontent.com/Best6626840/xauusd-m1-data/main/data")
"""
from pathlib import Path
import pandas as pd

YEARS = range(2011, 2027)
LOCAL = Path(__file__).resolve().parent / "data"


def load(start: int = 2011, end: int = 2026, base: str | None = None) -> pd.DataFrame:
    src = base.rstrip("/") if base else str(LOCAL)
    frames = [
        pd.read_csv(f"{src}/XAUUSDm_M1_{y}.csv.gz", parse_dates=["time_utc"])
        for y in YEARS if start <= y <= end
    ]
    df = pd.concat(frames, ignore_index=True)
    return df.set_index("time_utc").sort_index()


if __name__ == "__main__":
    d = load()
    print(d.shape, d.index[0], d.index[-1])
