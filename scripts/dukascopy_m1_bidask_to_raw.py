#!/usr/bin/env python3
"""
Fallback source for 2011-2016 when the Dukascopy tick feed throttles (HTTP 503) GitHub runners:
Dukascopy M1 BID + ASK candles mirrored at github.com/tradesensedev/dukascopy-data (release m1-XAUUSD).

Builds data_dukascopy_raw/{YYYY}/XAUUSD_M1_{YYYY}_{MM}.csv.gz with the same columns as the tick builder:
  time_utc, open, high, low, close   BID candle (exact)
  tick_volume                        PROXY = Dukascopy traded volume x 1e5 (not a tick count)
  spread_min/avg/max                 PROXY from ask-bid at open, high, low, close (points, 1 pt = $0.001)
calibrate_dukascopy.py then quantile-maps the proxies onto the real Exness distributions.

Usage: python scripts/dukascopy_m1_bidask_to_raw.py --src DIR_WITH_XAUUSD_<year>_<bid|ask>.csv.gz --years 2011 2016
"""
import argparse, os
import numpy as np
import pandas as pd

POINT = 0.001
URL = "https://github.com/tradesensedev/dukascopy-data/releases/download/m1-XAUUSD/XAUUSD_{y}_{s}.csv.gz"


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--src", default=None, help="local folder; if omitted files are read from the release URL")
    p.add_argument("--years", nargs=2, type=int, default=[2011, 2016])
    p.add_argument("--out", default="data_dukascopy_raw")
    a = p.parse_args()
    for y in range(a.years[0], a.years[1] + 1):
        src = lambda s: os.path.join(a.src, f"XAUUSD_{y}_{s}.csv.gz") if a.src else URL.format(y=y, s=s)
        b, k = pd.read_csv(src("bid")), pd.read_csv(src("ask"))
        m = b.merge(k, on="timestamp", suffixes=("", "_a"))
        sp = np.column_stack([(m[c + "_a"] - m[c]) / POINT for c in ["open", "high", "low", "close"]]).clip(min=0)
        out = pd.DataFrame({
            "time_utc": pd.to_datetime(m.timestamp, unit="ms"),
            "open": m.open, "high": m.high, "low": m.low, "close": m.close,
            "tick_volume": (m.volume * 1e5).round().clip(lower=1).astype(int),
            "spread_avg": sp.mean(axis=1).round(1), "spread_min": sp.min(axis=1).round(), "spread_max": sp.max(axis=1).round(),
        }).sort_values("time_utc")
        for mo, g in out.groupby(out.time_utc.dt.month):
            f = os.path.join(a.out, str(y), f"XAUUSD_M1_{y}_{mo:02d}.csv.gz")
            os.makedirs(os.path.dirname(f), exist_ok=True)
            g.to_csv(f, index=False, compression="gzip", float_format="%.3f")
        print(y, "bars", len(out), "bid-only dropped", len(b) - len(m), "spread_min median", out.spread_min.median(), flush=True)


if __name__ == "__main__":
    main()
