#!/usr/bin/env python3
"""
Download Dukascopy XAUUSD ticks (hourly .bi5 files) and build raw M1 bars
with the same columns as the Exness builder.

Source : https://datafeed.dukascopy.com/datafeed/XAUUSD/{YYYY}/{MM-1}/{DD}/{HH}h_ticks.bi5   (UTC)
Output : data_dukascopy_raw/{YYYY}/XAUUSD_M1_{YYYY}_{MM}.csv.gz
Columns: time_utc, open, high, low, close (BID), tick_volume (ticks per minute),
         spread_avg, spread_min, spread_max (points, 1 point = $0.001)

Usage:
  python scripts/dukascopy_ticks_to_m1.py --year 2012
  python scripts/dukascopy_ticks_to_m1.py --start 2011-01 --end 2011-03
"""
import argparse, json, lzma, os, random, sys, time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import urllib.request, urllib.error

import numpy as np
import pandas as pd

SYMBOL = "XAUUSD"
URL = "https://datafeed.dukascopy.com/datafeed/{s}/{y}/{m0:02d}/{d:02d}/{h:02d}h_ticks.bi5"
DIV = 1000.0          # Dukascopy stores XAUUSD prices as integer * 1000
POINT = 0.001
OUT_DIR = "data_dukascopy_raw"
LOG = os.path.join(OUT_DIR, "build_log.jsonl")
PAUSE = 0.25          # seconds between requests per thread
UA = {"User-Agent": "Mozilla/5.0 (xauusd-m1-data builder)"}
REC = np.dtype([("ms", ">u4"), ("ask", ">u4"), ("bid", ">u4"), ("av", ">f4"), ("bv", ">f4")])


def fetch(url, tries=10):
    """Polite download: 404 = no data; 503/429/timeouts = back off (up to 5 min) and retry."""
    err = None
    for t in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
                data = r.read()
            time.sleep(PAUSE)
            return data
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return b""
            err = e
        except Exception as e:
            err = e
        time.sleep(min(300, 5 * 2 ** t) + random.uniform(0, 5))
    raise RuntimeError(f"{url}: {err}")


def decode(raw, hour_start):
    if not raw:
        return None
    a = np.frombuffer(lzma.decompress(raw), dtype=REC)
    if len(a) == 0:
        return None
    t = np.datetime64(hour_start.replace(tzinfo=None), "ms") + a["ms"].astype("timedelta64[ms]")
    return pd.DataFrame({"t": t, "bid": a["bid"] / DIV, "ask": a["ask"] / DIV})


def market_hours(y, m):
    """All UTC hours of the month except the weekend (Fri 22h .. Sun 20h are skipped)."""
    h = datetime(y, m, 1, tzinfo=timezone.utc)
    end = datetime(y + (m == 12), m % 12 + 1, 1, tzinfo=timezone.utc)
    while h < end:
        wd = h.weekday()  # Mon=0
        if not (wd == 5 or (wd == 4 and h.hour >= 22) or (wd == 6 and h.hour < 20)):
            yield h
        h += timedelta(hours=1)


def month_ticks(y, m, threads):
    """Download every hour of the month. Failed hours get a slow second pass; any still failing
    are reported (not fatal) so one bad hour never throws away a whole month."""
    hours = list(market_hours(y, m))
    url = lambda h: URL.format(s=SYMBOL, y=h.year, m0=h.month - 1, d=h.day, h=h.hour)

    def safe(h):
        try:
            return h, fetch(url(h)), None
        except Exception as e:
            return h, None, str(e)

    with ThreadPoolExecutor(threads) as ex:
        res = list(ex.map(safe, hours))
    failed = [h for h, raw, e in res if e]
    if failed:
        print(f"  {len(failed)} hours failed, slow retry after 120 s", flush=True)
        time.sleep(120)
        again = {h: safe(h) for h in failed}
        res = [again.get(h, (h, raw, e)) if e else (h, raw, e) for h, raw, e in res]
    missing = [h.strftime("%Y-%m-%d %H:00") for h, raw, e in res if e]
    parts = [decode(raw, h) for h, raw, e in res if not e]
    parts = [p for p in parts if p is not None]
    if not parts:
        return None, len(hours), 0, missing
    df = pd.concat(parts, ignore_index=True).sort_values("t", kind="stable")
    return df, len(hours), len(parts), missing


def to_m1(df):
    df = df[(df.bid > 0) & (df.ask > 0) & (df.ask >= df.bid)].copy()
    df["sp"] = (df.ask - df.bid) / POINT
    g = df.groupby(df.t.dt.floor("min"))
    bars = pd.DataFrame({
        "open": g.bid.first(), "high": g.bid.max(), "low": g.bid.min(), "close": g.bid.last(),
        "tick_volume": g.bid.size(),
        "spread_avg": g.sp.mean().round(1), "spread_min": g.sp.min().round(0), "spread_max": g.sp.max().round(0),
    })
    bars.index.name = "time_utc"
    return bars.reset_index()


def log(rec):
    os.makedirs(OUT_DIR, exist_ok=True)
    rec["run_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with open(LOG, "a") as f:
        f.write(json.dumps(rec) + "\n")


def months(start, end):
    y, m = map(int, start.split("-")); ey, em = map(int, end.split("-"))
    while (y, m) <= (ey, em):
        yield y, m
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--year", type=int); p.add_argument("--start"); p.add_argument("--end")
    p.add_argument("--threads", type=int, default=2); p.add_argument("--force", action="store_true")
    a = p.parse_args()
    if a.year:
        a.start, a.end = f"{a.year}-01", f"{a.year}-12"
    failed = 0
    for y, m in months(a.start, a.end):
        out = os.path.join(OUT_DIR, str(y), f"{SYMBOL}_M1_{y}_{m:02d}.csv.gz")
        if os.path.exists(out) and not a.force:
            print(f"{y}-{m:02d}: exists, skip", flush=True); continue
        t0 = time.time()
        try:
            ticks, nh, nh_data, missing = month_ticks(y, m, a.threads)
            if ticks is None:
                print(f"{y}-{m:02d}: no data", flush=True); log({"month": f"{y}-{m:02d}", "status": "missing"}); continue
            med = float(ticks.bid.median())
            if not (100 < med < 20000):
                raise ValueError(f"implausible price median {med} (divisor?)")
            bars = to_m1(ticks)
            os.makedirs(os.path.dirname(out), exist_ok=True)
            bars.to_csv(out, index=False, compression="gzip", float_format="%.3f")
            rec = {"month": f"{y}-{m:02d}", "status": "ok", "ticks": len(ticks), "bars": len(bars),
                   "hours_requested": nh, "hours_with_ticks": nh_data,
                   "first": str(bars.time_utc.min()), "last": str(bars.time_utc.max()),
                   "price_median": round(med, 2), "failed_hours": missing, "spread_median": float(bars.spread_min.median()),
                   "secs": round(time.time() - t0)}
            print(f"{y}-{m:02d}: {rec}", flush=True); log(rec)
        except Exception as e:
            failed += 1
            print(f"{y}-{m:02d}: ERROR {e}", flush=True); log({"month": f"{y}-{m:02d}", "status": "error", "error": str(e)[:300]})
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
