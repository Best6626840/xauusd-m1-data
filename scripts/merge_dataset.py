#!/usr/bin/env python3
"""
Merge real Exness bars (data_exness/) and simulated Exness bars (data_dukascopy_adj/) into
the main dataset data/XAUUSDm_M1_<year>.csv.gz.

Columns: time_utc, open, high, low, close (bid), tick_volume,
         spread_points (= minimum spread in the minute, same meaning as MT5 bar spread),
         spread_avg, spread_max, source ('exness' | 'simulated')

Simulated bars also get the Exness holiday calendar (observed on Exness 2015-2026):
  - Good Friday, Dec 25, Jan 1 and their Monday substitutes: closed until 23:00 UTC
  - US holidays (MLK, Presidents, Memorial, Independence, Labor, Thanksgiving): no bars 13:30-18:00 New York
  - Day after Thanksgiving: closed after 13:45 New York; Dec 24: closed after 12:15 New York
"""
import glob, gzip, os
from datetime import date, timedelta

import pandas as pd

OUT = "data"
COLS = ["time_utc", "open", "high", "low", "close", "tick_volume",
        "spread_points", "spread_avg", "spread_max", "source"]


def easter(y):
    a, b, c = y % 19, y // 100, y % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25; g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    mo = (h + l - 7 * m + 114) // 31; da = (h + l - 7 * m + 114) % 31 + 1
    return date(y, mo, da)


def nth(y, mo, wd, n):           # n-th weekday (Mon=0) of month; n=-1 = last
    if n > 0:
        d = date(y, mo, 1); d += timedelta((wd - d.weekday()) % 7); return d + timedelta(7 * (n - 1))
    d = date(y + (mo == 12), mo % 12 + 1, 1) - timedelta(1); return d - timedelta((d.weekday() - wd) % 7)


def observed(d):
    return d + timedelta(1) if d.weekday() == 6 else (d - timedelta(1) if d.weekday() == 5 else d)


def calendar(y):
    closed = {easter(y) - timedelta(2), date(y, 12, 25), date(y, 1, 1),
              observed(date(y, 12, 25)), observed(date(y, 1, 1))}
    us = {nth(y, 1, 0, 3), nth(y, 2, 0, 3), nth(y, 5, 0, -1), observed(date(y, 7, 4)),
          nth(y, 9, 0, 1), nth(y, 11, 3, 4)}
    early = {nth(y, 11, 3, 4) + timedelta(1): (13, 45), date(y, 12, 24): (12, 15)}
    return closed, us, early


def holiday_mask(t):
    """True for bars Exness would not have (simulated period only)."""
    ny = t.dt.tz_localize("UTC").dt.tz_convert("America/New_York")
    nyd, nyhm = ny.dt.date, ny.dt.hour * 60 + ny.dt.minute
    utcd, utch = t.dt.date, t.dt.hour
    drop = pd.Series(False, index=t.index)
    for y in sorted(set(t.dt.year)):
        closed, us, early = calendar(y)
        drop |= utcd.isin(closed) & (utch < 23)
        drop |= nyd.isin(us) & (nyhm >= 13 * 60 + 30) & (nyhm < 18 * 60)
        for d, (hh, mm) in early.items():
            drop |= (nyd == d) & (nyhm >= hh * 60 + mm) & (nyhm < 18 * 60)
    return drop


def write_if_changed(df, path):
    """Write gzip CSV only when the content differs (gzip bytes vary by zlib version / mtime,
    so rewriting identical data would add ~100 MB of git history every month)."""
    text = df.to_csv(index=False, float_format="%.3f").encode()
    if os.path.exists(path):
        with gzip.open(path, "rb") as f:
            if f.read() == text:
                return False
    with open(path, "wb") as raw, gzip.GzipFile(fileobj=raw, mode="wb", mtime=0, filename="") as f:
        f.write(text)
    return True


def read(pattern):
    fs = sorted(glob.glob(pattern))
    return pd.concat([pd.read_csv(f, parse_dates=["time_utc"]) for f in fs], ignore_index=True) if fs else pd.DataFrame()


def main():
    ex = read("data_exness/*/XAUUSDm_M1_*.csv.gz"); ex["source"] = "exness"
    sim = read("data_dukascopy_adj/*/XAUUSDm_M1_*.csv.gz"); sim["source"] = "simulated"
    ex_start = ex.time_utc.min()
    sim = sim[sim.time_utc < ex_start]
    hm = holiday_mask(sim.time_utc)
    print(f"simulated bars {len(sim):,}, removed by Exness holiday calendar {int(hm.sum()):,}")
    sim = sim[~hm]
    df = pd.concat([sim, ex], ignore_index=True).rename(columns={"spread_min": "spread_points"})
    df = df.sort_values("time_utc").drop_duplicates("time_utc", keep="last")[COLS]
    df["tick_volume"] = df.tick_volume.astype(int)
    df["spread_points"] = df.spread_points.round().astype(int)
    df["spread_max"] = df.spread_max.round().astype(int)
    os.makedirs(OUT, exist_ok=True)
    changed = [y for y, g in df.groupby(df.time_utc.dt.year)
               if write_if_changed(g, os.path.join(OUT, f"XAUUSDm_M1_{y}.csv.gz"))]
    if write_if_changed(df.loc[df.source != "exness", ["time_utc", "source"]], os.path.join(OUT, "filled_bars.csv.gz")):
        changed.append("filled_bars")
    print("files rewritten:", changed or "none")
    s = df.groupby([df.time_utc.dt.year, "source"]).size().unstack(fill_value=0)
    print(s.to_string())
    print(f"total {len(df):,} bars  {df.time_utc.min()} -> {df.time_utc.max()}  exness starts {ex_start}")


if __name__ == "__main__":
    main()
