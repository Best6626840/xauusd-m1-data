#!/usr/bin/env python3
"""
Calibrate Dukascopy M1 (data_dukascopy_raw/) to look like Exness XAUUSDm M1 (data_exness/),
using the months where both exist, then write adjusted bars for the period before Exness starts.

What is adjusted (all fitted on the overlap, Exness = target):
  1. Trading hours : drop Dukascopy minutes that Exness does not trade
                     (key = US-DST flag x weekday x minute-of-day, ratio of bar counts)
  2. Price         : constant offset = median(Exness close - Dukascopy close)
  3. Spread        : quantile mapping per UTC hour for spread_min / spread_avg / spread_max
  4. tick_volume   : quantile mapping per UTC hour
Quantile mapping keeps the timing of spikes (news, rollover) from Dukascopy but gives them
the Exness distribution. Values above / below the fitted range are scaled by the end ratio.

Honest check: the fit uses TRAIN months only; VALIDATE months are compared raw vs adjusted
against real Exness bars. The final mapping is then refitted on all overlap months.

Output: data_dukascopy_adj/{YYYY}/XAUUSDm_M1_{YYYY}_{MM}.csv.gz  (same columns as data_exness)
        data_dukascopy_adj/calibration.json, data_dukascopy_adj/calibration_report.md
"""
import argparse, glob, json, os
from datetime import datetime, timezone

import numpy as np
import pandas as pd

EX_DIR, DU_DIR, OUT_DIR = "data_exness", "data_dukascopy_raw", "data_dukascopy_adj"
COLS = ["spread_min", "spread_avg", "spread_max", "tick_volume"]
QS = np.linspace(0, 1, 201)


def months(start, end):
    y, m = map(int, start.split("-")); ey, em = map(int, end.split("-"))
    while (y, m) <= (ey, em):
        yield y, m
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)


def load(dirname, prefix, mlist):
    parts = []
    for y, m in mlist:
        f = os.path.join(dirname, str(y), f"{prefix}_M1_{y}_{m:02d}.csv.gz")
        if os.path.exists(f):
            parts.append(pd.read_csv(f, parse_dates=["time_utc"]))
    if not parts:
        return pd.DataFrame()
    return pd.concat(parts, ignore_index=True)


def us_summer(ts):
    """US DST flag per timestamp (2nd Sunday of March .. 1st Sunday of November)."""
    d = ts.dt.normalize()
    y = d.dt.year
    mar1 = pd.to_datetime(y.astype(str) + "-03-01"); nov1 = pd.to_datetime(y.astype(str) + "-11-01")
    start = mar1 + pd.to_timedelta((6 - mar1.dt.weekday) % 7 + 7, unit="D")
    end = nov1 + pd.to_timedelta((6 - nov1.dt.weekday) % 7, unit="D")
    return ((d >= start) & (d < end)).astype(int)


def key(ts):
    return us_summer(ts) * 100000 + ts.dt.weekday * 10000 + ts.dt.hour * 60 + ts.dt.minute


# ---------------------------------------------------------------- fitting
def fit(ex, du):
    m = ex.merge(du, on="time_utc", suffixes=("_ex", "_du"))
    cal = {"n_pairs": int(len(m))}
    cal["price_offset"] = round(float((m.close_ex - m.close_du).median()), 4)
    # trading-hours mask
    kx, kd = key(ex.time_utc).value_counts(), key(du.time_utc).value_counts()
    ratio = (kx.reindex(kd.index).fillna(0) / kd)
    cal["drop_keys"] = sorted(int(k) for k in ratio[(kd >= 3) & (ratio < 0.10)].index)
    # quantile maps per UTC hour
    cal["qmap"] = {}
    hr = m.time_utc.dt.hour
    for c in COLS:
        cal["qmap"][c] = {}
        for h in range(24):
            sel = m[hr == h]
            if len(sel) < 200:
                continue
            dq = np.quantile(sel[c + "_du"], QS); eq = np.quantile(sel[c + "_ex"], QS)
            cal["qmap"][c][h] = [dq.round(3).tolist(), eq.round(3).tolist()]
    return cal


def qmap(x, dq, eq):
    dq = np.maximum.accumulate(np.asarray(dq, float)); eq = np.asarray(eq, float)
    dq = dq + np.arange(len(dq)) * 1e-9
    y = np.interp(x, dq, eq)
    hi, lo = x > dq[-1], x < dq[0]
    y[hi] = x[hi] * (eq[-1] / max(dq[-1], 1e-9))
    y[lo] = x[lo] * (eq[0] / max(dq[0], 1e-9))
    return y


def apply(du, cal):
    d = du.copy()
    if cal["drop_keys"]:
        d = d[~key(d.time_utc).isin(set(cal["drop_keys"]))]
    for c in ["open", "high", "low", "close"]:
        d[c] = (d[c] + cal["price_offset"]).round(3)
    hr = d.time_utc.dt.hour.values
    for c in COLS:
        x = d[c].values.astype(float); y = x.copy()
        for h, (dq, eq) in cal["qmap"][c].items():
            sel = hr == int(h)
            y[sel] = qmap(x[sel], dq, eq)
        d[c] = y
    d["tick_volume"] = d.tick_volume.round().clip(lower=1).astype(int)
    d["spread_min"] = d.spread_min.round().clip(lower=0)
    d["spread_max"] = np.maximum(d.spread_max.round(), d.spread_min)
    d["spread_avg"] = d.spread_avg.clip(lower=d.spread_min, upper=d.spread_max).round(1)
    return d


# ---------------------------------------------------------------- validation
def compare(ex, du, label):
    m = ex.merge(du, on="time_utc", suffixes=("_ex", "_du"))
    diff = m.close_ex - m.close_du
    hr = m.time_utc.dt.hour
    med_ex = m.groupby(hr).spread_min_ex.median(); med_du = m.groupby(hr).spread_min_du.median()
    return {
        "set": label,
        "exness_bars": len(ex), "duka_bars": len(du),
        "exness_bars_covered_%": round(100 * len(m) / max(len(ex), 1), 2),
        "duka_extra_bars_%": round(100 * (len(du) - len(m)) / max(len(du), 1), 2),
        "close_diff_mean": round(float(diff.mean()), 4),
        "close_absdiff_median": round(float(diff.abs().median()), 4),
        "close_absdiff_p95": round(float(diff.abs().quantile(.95)), 4),
        "spread_min_median_ex": float(m.spread_min_ex.median()), "spread_min_median_du": float(m.spread_min_du.median()),
        "spread_min_hourly_median_abs_err": round(float((med_ex - med_du).abs().mean()), 1),
        "spread_avg_mean_ex": round(float(m.spread_avg_ex.mean()), 1), "spread_avg_mean_du": round(float(m.spread_avg_du.mean()), 1),
        "tick_volume_median_ex": float(m.tick_volume_ex.median()), "tick_volume_median_du": float(m.tick_volume_du.median()),
    }


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--train", default="2015-08:2016-06")
    p.add_argument("--validate", default="2016-07:2016-12")
    p.add_argument("--apply-from", default="2011-01")
    a = p.parse_args()
    tr, va = [s.split(":") for s in (a.train, a.validate)]
    tr_m, va_m = list(months(*tr)), list(months(*va))

    ex_tr, du_tr = load(EX_DIR, "XAUUSDm", tr_m), load(DU_DIR, "XAUUSD", tr_m)
    ex_va, du_va = load(EX_DIR, "XAUUSDm", va_m), load(DU_DIR, "XAUUSD", va_m)
    if ex_tr.empty or du_tr.empty or ex_va.empty or du_va.empty:
        raise SystemExit("missing overlap data (need data_exness and data_dukascopy_raw for train+validate months)")
    ex_start = ex_tr.time_utc.min()
    du_tr = du_tr[du_tr.time_utc >= ex_start]

    cal_tr = fit(ex_tr, du_tr)
    rows = [compare(ex_va, du_va, "validate RAW"), compare(ex_va, apply(du_va, cal_tr), "validate ADJUSTED")]

    cal = fit(pd.concat([ex_tr, ex_va]), pd.concat([du_tr, du_va]))      # final fit on all overlap
    cal.update({"train": a.train, "validate": a.validate, "exness_start": str(ex_start),
                "built_at": datetime.now(timezone.utc).isoformat(timespec="seconds")})

    os.makedirs(OUT_DIR, exist_ok=True)
    written = []
    for f in sorted(glob.glob(os.path.join(DU_DIR, "*", "XAUUSD_M1_*.csv.gz"))):
        y, mth = map(int, os.path.basename(f)[10:17].split("_"))
        if (y, mth) < tuple(map(int, a.apply_from.split("-"))):
            continue
        du = pd.read_csv(f, parse_dates=["time_utc"])
        du = du[du.time_utc < ex_start]
        if du.empty:
            continue
        adj = apply(du, cal)
        out = os.path.join(OUT_DIR, str(y), f"XAUUSDm_M1_{y}_{mth:02d}.csv.gz")
        os.makedirs(os.path.dirname(out), exist_ok=True)
        adj.to_csv(out, index=False, compression="gzip", float_format="%.3f")
        written.append((f"{y}-{mth:02d}", len(du), len(adj)))

    json.dump(cal, open(os.path.join(OUT_DIR, "calibration.json"), "w"))
    with open(os.path.join(OUT_DIR, "calibration_report.md"), "w") as r:
        r.write("# Dukascopy -> Exness calibration\n\n")
        r.write(f"Train {a.train} · validate {a.validate} · Exness starts {ex_start}\n\n")
        r.write(f"Final fit: price offset **{cal['price_offset']:+.3f} $**, "
                f"{len(cal['drop_keys'])} minute-of-week slots dropped (Exness not trading), "
                f"{cal['n_pairs']:,} matched bars\n\n")
        r.write("## Validation (fit on train only, scored on held-out months)\n\n")
        keys = list(rows[0].keys())
        r.write("| metric | " + " | ".join(x["set"] for x in rows) + " |\n|---|" + "---|" * len(rows) + "\n")
        for k in keys[1:]:
            r.write(f"| {k} | " + " | ".join(str(x[k]) for x in rows) + " |\n")
        r.write("\n## Adjusted months written\n\n| month | raw bars | adjusted bars |\n|---|---|---|\n")
        for mo, nr, na in written:
            r.write(f"| {mo} | {nr} | {na} |\n")
    print(open(os.path.join(OUT_DIR, "calibration_report.md")).read()[:3000])


if __name__ == "__main__":
    main()
