#!/usr/bin/env python3
"""
Build M1 bid bars for the PortV41 markets (one symbol per run).

exness    : Exness public tick history, https://ticks.ex2archive.com/ticks/{SYM}/{YYYY}/{MM}/Exness_{SYM}_{YYYY}_{MM}.zip
            (the running month is taken from the daily files when they exist)
dukascopy : Dukascopy M1 BID+ASK candles mirrored at github.com/tradesensedev/dukascopy-data, only for the
            time before the first Exness tick. Not adjusted to Exness.

Output: markets/{SYM}/{SYM}_M1_{YYYY}.csv.gz + meta.json
Usage : python scripts/portfolio_m1.py EURUSDm EURUSD --from-year 2010
"""
import argparse, calendar, gzip, io, json, os, sys
from datetime import datetime, timezone

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from exness_ticks_to_m1 import BASE, download, months, ticks_from_zip, url_for

DUKA = "https://github.com/tradesensedev/dukascopy-data/releases/download/m1-{s}/{s}_{y}_{b}.csv.gz"
MONTH_MIN = "2015-01"


def exness_m1(t):
    t = t[(t.bid > 0) & (t.ask > 0)].copy()
    t["sp"] = t.ask - t.bid
    g = t.groupby(t.t.dt.floor("min"))
    b = pd.DataFrame({"open": g.bid.first(), "high": g.bid.max(), "low": g.bid.min(), "close": g.bid.last(),
                      "tick_volume": g.bid.size(), "sp_min": g.sp.min(), "sp_avg": g.sp.mean(), "sp_max": g.sp.max()})
    b.index = b.index.tz_convert(None)
    return b


def digits_of(x):
    """Smallest number of decimals that represents 99.9% of the prices."""
    for d in range(0, 7):
        if (np.abs(x - np.round(x, d)) < 1e-8).mean() > 0.999:
            return d
    return 6


def exness(sym, first=MONTH_MIN):
    out, log, digs = [], [], []
    now = datetime.now(timezone.utc)
    for y, m in months(first, f"{now.year}-{now.month:02d}"):
        raw = download(url_for(sym, y, m))
        parts = []
        if raw is not None:
            parts.append(ticks_from_zip(raw))
        elif (y, m) == (now.year, now.month):                       # running month: daily files
            for d in range(1, calendar.monthrange(y, m)[1] + 1):
                r = download(f"{BASE}/{sym}/{y}/{m:02d}/{d:02d}/Exness_{sym}_{y}_{m:02d}_{d:02d}.zip")
                if r is not None:
                    parts.append(ticks_from_zip(r))
        if not parts:
            log.append({"month": f"{y}-{m:02d}", "status": "missing"})
            continue
        t = pd.concat(parts).sort_values("t", kind="stable")
        digs.append(digits_of(t.bid.values[:: max(1, len(t) // 20000)]))
        b = exness_m1(t)
        log.append({"month": f"{y}-{m:02d}", "status": "ok", "ticks": len(t), "bars": len(b), "digits": digs[-1],
                    "first": str(b.index[0]), "last": str(b.index[-1])})
        print(log[-1], flush=True)
        out.append(b)
        del t, parts, raw
    if not out:
        return None, log, 0
    e = pd.concat(out).sort_index()
    return e[~e.index.duplicated()], log, max(digs)


def dukascopy(s, y0, end):
    out = []
    for y in range(y0, end.year + 1):
        side = {}
        for b in ("bid", "ask"):
            raw = download(DUKA.format(s=s, y=y, b=b))
            if raw is not None:
                side[b] = pd.read_csv(io.BytesIO(gzip.decompress(raw))).drop_duplicates("timestamp").set_index("timestamp")
        if len(side) < 2:
            print("dukascopy", s, y, "missing", flush=True)
            continue
        x = side["bid"].join(side["ask"], rsuffix="_a", how="inner")
        x = x[~((x.high == x.low) & (x.volume == 0))]                # flat filler minutes
        sp = np.stack([x[k + "_a"] - x[k] for k in ("open", "close")], 1).clip(min=0)
        x.index = pd.to_datetime(x.index, unit="ms")
        out.append(pd.DataFrame({"open": x.open, "high": x.high, "low": x.low, "close": x.close, "tick_volume": 0,
                                 "sp_min": sp.min(1), "sp_avg": sp.mean(1), "sp_max": sp.max(1)}, index=x.index))
        print("dukascopy", s, y, len(out[-1]), flush=True)
    if not out:
        return None
    d = pd.concat(out).sort_index()
    return d[d.index < end]


def main():
    p = argparse.ArgumentParser()
    p.add_argument("symbol"); p.add_argument("duka"); p.add_argument("--from-year", type=int, default=2010)
    p.add_argument("--only-month", help="YYYY-MM = the running month: write only that month to {SYM}_M1_YYYY_MM.csv.gz (used for XAUUSDm, whose main data is in data/)")
    a = p.parse_args()
    e, log, dg = exness(a.symbol, a.only_month or MONTH_MIN)
    if e is None:
        print("NO EXNESS DATA for", a.symbol); sys.exit(1)
    e["source"] = "exness"
    d = dukascopy(a.duka, a.from_year, e.index[0]) if a.duka != "-" else None
    if d is not None:
        d["source"] = "dukascopy"
        e = pd.concat([d, e]).sort_index()
    pt = 10.0 ** -dg
    for o, n in (("sp_min", "spread_points"), ("sp_avg", "spread_avg"), ("sp_max", "spread_max")):
        e[n] = (e[o] / pt).round(1 if n == "spread_avg" else 0)
    e = e[["open", "high", "low", "close", "tick_volume", "spread_points", "spread_avg", "spread_max", "source"]]
    e.index.name = "time_utc"
    x = e[e.source == "exness"]
    meta = {"symbol": a.symbol, "digits": dg, "point": pt, "bars": len(e), "bars_exness": len(x),
            "first": str(e.index[0]), "first_exness": str(x.index[0]), "last": str(e.index[-1]),
            "bad_ohlc": int(((e.high < e[["open", "close"]].max(axis=1)) | (e.low > e[["open", "close"]].min(axis=1))).sum()),
            "negative_spread": int((e.spread_points < 0).sum()), "duplicate_times": int(e.index.duplicated().sum()),
            "built": datetime.now(timezone.utc).isoformat(timespec="seconds"), "months": log}
    out = f"markets/{a.symbol}"
    os.makedirs(out, exist_ok=True)
    for y, g in e.groupby(e.index.year):
        y = a.only_month.replace("-", "_") if a.only_month else y
        g = g.reset_index()
        for c in ("open", "high", "low", "close"):
            g[c] = g[c].map(lambda v: f"{v:.{dg}f}")
        for c in ("spread_points", "spread_max"):
            g[c] = g[c].astype("int64")
        g.to_csv(f"{out}/{a.symbol}_M1_{y}.csv.gz", index=False, compression={"method": "gzip", "compresslevel": 9, "mtime": 0})
    json.dump(meta, open(f"{out}/meta.json", "w"), indent=1)
    print({k: v for k, v in meta.items() if k != "months"})


if __name__ == "__main__":
    main()
