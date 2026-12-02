#!/usr/bin/env python3
"""
Download Exness public tick history and build M1 bars.

Source : https://ticks.ex2archive.com/ticks/{SYMBOL}/{YYYY}/{MM}/Exness_{SYMBOL}_{YYYY}_{MM}.zip
Output : data_exness/{YYYY}/{SYMBOL}_M1_{YYYY}_{MM}.csv.gz
Columns: time_utc, open, high, low, close   (BID prices)
         tick_volume                         (number of ticks in the minute)
         spread_avg, spread_min, spread_max  (ask-bid in points, 1 point = POINT)

Usage:
  python scripts/exness_ticks_to_m1.py probe  --symbol XAUUSDm --from-year 2010
  python scripts/exness_ticks_to_m1.py build  --symbol XAUUSDm --start 2024-01 --end 2024-03
  python scripts/exness_ticks_to_m1.py build  --symbol XAUUSDm --last-month
  python scripts/exness_ticks_to_m1.py build  --zip local.zip --symbol XAUUSDm --start 2024-01 --end 2024-01
"""
import argparse, io, json, os, sys, time, zipfile
from datetime import datetime, timezone
import urllib.request, urllib.error

import pandas as pd

BASE = "https://ticks.ex2archive.com/ticks"
POINT = 0.001          # XAUUSDm: 1 point = $0.001
OUT_DIR = "data_exness"
LOG = os.path.join(OUT_DIR, "build_log.jsonl")
UA = {"User-Agent": "Mozilla/5.0 (xauusd-m1-data builder)"}


def url_for(symbol, y, m):
    return f"{BASE}/{symbol}/{y}/{m:02d}/Exness_{symbol}_{y}_{m:02d}.zip"


def exists(url):
    req = urllib.request.Request(url, method="HEAD", headers=UA)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status == 200, int(r.headers.get("Content-Length") or 0)
    except urllib.error.HTTPError as e:
        if e.code in (403, 404):
            return False, 0
        raise


def download(url, tries=4):
    for t in range(1, tries + 1):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=600) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code in (403, 404):
                return None
            err = e
        except Exception as e:  # network hiccup
            err = e
        print(f"  retry {t}/{tries}: {err}", flush=True)
        time.sleep(15 * t)
    raise RuntimeError(f"download failed: {url}")


def pick(cols, *keys):
    for c in cols:
        lc = c.lower()
        if any(k in lc for k in keys):
            return c
    raise KeyError(f"no column matching {keys} in {list(cols)}")


def ticks_from_zip(raw):
    """Read the CSV inside the zip. Column names are detected, not assumed."""
    zf = zipfile.ZipFile(io.BytesIO(raw))
    name = next(n for n in zf.namelist() if n.lower().endswith(".csv"))
    with zf.open(name) as f:
        head = pd.read_csv(f, nrows=5)
    tcol, bcol, acol = pick(head.columns, "time"), pick(head.columns, "bid"), pick(head.columns, "ask")
    print(f"  csv={name} columns={list(head.columns)} sample={head.iloc[0].to_dict()}", flush=True)
    with zf.open(name) as f:
        df = pd.read_csv(f, usecols=[tcol, bcol, acol])
    df.columns = ["t", "bid", "ask"]
    if pd.api.types.is_numeric_dtype(df["t"]):          # epoch ms
        df["t"] = pd.to_datetime(df["t"], unit="ms", utc=True)
    else:
        df["t"] = pd.to_datetime(df["t"], utc=True, format="mixed")
    return df.dropna().sort_values("t", kind="stable")


def to_m1(df):
    df = df[(df.bid > 0) & (df.ask > 0)].copy()
    df["sp"] = (df.ask - df.bid) / POINT
    g = df.groupby(df.t.dt.floor("min"))
    bars = pd.DataFrame({
        "open": g.bid.first(), "high": g.bid.max(), "low": g.bid.min(), "close": g.bid.last(),
        "tick_volume": g.bid.size(),
        "spread_avg": g.sp.mean().round(1), "spread_min": g.sp.min().round(0), "spread_max": g.sp.max().round(0),
    })
    bars.index = bars.index.tz_convert(None)
    bars.index.name = "time_utc"
    return bars.reset_index()


def checks(bars):
    bad_ohlc = int(((bars.high < bars[["open", "close"]].max(axis=1)) |
                    (bars.low > bars[["open", "close"]].min(axis=1))).sum())
    return {
        "bars": len(bars),
        "first": str(bars.time_utc.min()), "last": str(bars.time_utc.max()),
        "dup_times": int(bars.time_utc.duplicated().sum()),
        "bad_ohlc": bad_ohlc,
        "neg_spread": int((bars.spread_min < 0).sum()),
        "weekend_bars": int((bars.time_utc.dt.day_of_week == 5).sum()),
        "spread_median": float(bars.spread_avg.median()) if len(bars) else None,
    }


def months(start, end):
    y, m = map(int, start.split("-"))
    ey, em = map(int, end.split("-"))
    while (y, m) <= (ey, em):
        yield y, m
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)


def log(rec):
    os.makedirs(OUT_DIR, exist_ok=True)
    rec["run_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with open(LOG, "a") as f:
        f.write(json.dumps(rec) + "\n")


def cmd_probe(a):
    now = datetime.now(timezone.utc)
    found = []
    for y in range(a.from_year, now.year + 1):
        for m in (1, 6):
            ok, size = exists(url_for(a.symbol, y, m))
            print(f"{y}-{m:02d}: {'YES' if ok else 'no '} {size/1e6:.1f} MB", flush=True)
            if ok:
                found.append(f"{y}-{m:02d}")
    # refine: first month of the first year that has data (check Jan..Dec of year before first hit)
    if found:
        fy = int(found[0][:4])
        for y, m in months(f"{fy-1}-01", found[0]):
            if exists(url_for(a.symbol, y, m))[0]:
                print(f"FIRST AVAILABLE MONTH: {y}-{m:02d}")
                break
    else:
        print("NO DATA FOUND for symbol", a.symbol)


def cmd_build(a):
    if a.last_month:
        now = datetime.now(timezone.utc)
        y, m = (now.year - 1, 12) if now.month == 1 else (now.year, now.month - 1)
        a.start = a.end = f"{y}-{m:02d}"
    failed = 0
    for y, m in months(a.start, a.end):
        out = os.path.join(OUT_DIR, str(y), f"{a.symbol}_M1_{y}_{m:02d}.csv.gz")
        if os.path.exists(out) and not a.force:
            print(f"{y}-{m:02d}: exists, skip", flush=True)
            continue
        url = url_for(a.symbol, y, m)
        print(f"{y}-{m:02d}: {url}", flush=True)
        raw = open(a.zip, "rb").read() if a.zip else download(url)
        if raw is None:
            print("  not available (404/403)", flush=True)
            log({"month": f"{y}-{m:02d}", "status": "missing"})
            continue
        try:
            ticks = ticks_from_zip(raw)
            bars = to_m1(ticks)
            q = checks(bars)
            os.makedirs(os.path.dirname(out), exist_ok=True)
            bars.to_csv(out, index=False, compression="gzip", float_format="%.3f")
            print(f"  ticks={len(ticks):,} {q}", flush=True)
            log({"month": f"{y}-{m:02d}", "status": "ok", "ticks": len(ticks), "zip_mb": round(len(raw) / 1e6, 1), **q})
        except Exception as e:
            failed += 1
            print(f"  ERROR: {e}", flush=True)
            log({"month": f"{y}-{m:02d}", "status": "error", "error": str(e)[:300]})
        del raw
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="cmd", required=True)
    pr = sub.add_parser("probe"); pr.add_argument("--symbol", default="XAUUSDm"); pr.add_argument("--from-year", type=int, default=2010)
    b = sub.add_parser("build"); b.add_argument("--symbol", default="XAUUSDm")
    b.add_argument("--start"); b.add_argument("--end"); b.add_argument("--last-month", action="store_true")
    b.add_argument("--force", action="store_true"); b.add_argument("--zip", help="use a local zip (testing)")
    a = p.parse_args()
    cmd_probe(a) if a.cmd == "probe" else cmd_build(a)
