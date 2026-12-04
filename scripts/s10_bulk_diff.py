"""Day 2 addition 1: re-download EIA-930 BALANCE bulk files and diff against the Day 1 copies.
A) the exact Day 1 file (2026 Jan-Jun CSV), all numeric columns.
B) all 23 BALANCE files (2015-07 .. 2026-12), core columns (D, DF, NG, TI, D_adj) vs the Day 1 Parquet cache,
   to see how far back revisions reach."""
import os, io, json, requests, pandas as pd, numpy as np
ROOT = os.path.expanduser("~/grid-spike"); D = os.path.join(ROOT, "data"); OUT = os.path.join(ROOT, "out")
B = "https://www.eia.gov/electricity/gridmonitor/sixMonthFiles/"
KEY = ["Balancing Authority", "UTC Time at End of Hour"]
COLS = {"Demand (MW)": "D", "Demand Forecast (MW)": "DF", "Net Generation (MW)": "NG", "Total Interchange (MW)": "TI", "Demand (MW) (Adjusted)": "D_adj"}

def get(f):
    for i in range(4):
        try:
            r = requests.get(B + f, timeout=300); r.raise_for_status(); break
        except requests.RequestException as e:
            print("retry", f, i, type(e).__name__)
            if i == 3: raise
    return pd.read_csv(io.BytesIO(r.content), low_memory=False, thousands=","), r.headers.get("Last-Modified")
import sys
ONLY = sys.argv[1:]  # e.g. EIA930_BALANCE_2025_Jul_Dec.csv: rerun part B for just these files (skips part A)

def diff(a, b, key, cols):
    """long table of changed cells between frames a (day1) and b (day2) on shared keys."""
    m = a.merge(b, on=key, how="outer", suffixes=("_1", "_2"), indicator=True)
    out = []
    for c in cols:
        if f"{c}_1" not in m or f"{c}_2" not in m: continue
        x, y = pd.to_numeric(m[f"{c}_1"], errors="coerce"), pd.to_numeric(m[f"{c}_2"], errors="coerce")
        both = m._merge == "both"
        ch = both & ~((x == y) | (x.isna() & y.isna()))
        if ch.any():
            d = m.loc[ch, key].copy(); d["col"] = c; d["v1"] = x[ch].values; d["v2"] = y[ch].values; out.append(d)
    rows = {"only_day1": int((m._merge == "left_only").sum()), "only_day2": int((m._merge == "right_only").sum()), "shared": int((m._merge == "both").sum())}
    ch = pd.concat(out, ignore_index=True) if out else pd.DataFrame(columns=key + ["col", "v1", "v2"])
    ch["kind"] = np.select([ch.v1.isna(), ch.v2.isna()], ["null->value", "value->null"], "value->value")
    ch["abs_delta"] = (ch.v2 - ch.v1).abs(); ch["pct_delta"] = 100 * ch.abs_delta / ch.v1.abs().replace(0, np.nan)
    return ch, rows

res = {}
if not ONLY:
    # ---------- A: exact Day 1 file, all columns
    f = "EIA930_BALANCE_2026_Jan_Jun.csv"
    a = pd.read_csv(os.path.join(D, f), low_memory=False, thousands=",")
    b, lm = get(f); b.to_csv(os.path.join(D, "day2_" + f), index=False)
    num = [c for c in a.columns if c not in KEY + ["Data Date", "Hour Number", "Local Time at End of Hour", "Region"]]
    chA, rowsA = diff(a, b, KEY, num)
    chA.to_parquet(os.path.join(OUT, "s10a_bulk_2026H1_changed_cells.parquet"))
    vv = chA[chA.kind == "value->value"]
    res["A_same_file"] = {"file": f, "day1_downloaded_local_mtime": "2026-11-26 17:14 (local) = 22:14 UTC", "day1_last_modified": "Thu, 26 Nov 2026 15:41:38 GMT",
        "day2_last_modified": lm, "rows": rowsA, "cells_compared": rowsA["shared"] * len(num), "cells_changed": len(chA),
        "by_kind": chA.kind.value_counts().to_dict(), "by_column_top": chA.col.value_counts().head(12).to_dict(),
        "bas_changed": sorted(chA["Balancing Authority"].unique().tolist()),
        "by_ba": chA.groupby("Balancing Authority").size().sort_values(ascending=False).to_dict(),
        "value_changes_abs_MW": vv.abs_delta.describe().round(1).to_dict() if len(vv) else None}
    print(json.dumps(res["A_same_file"], indent=1, default=str)[:4000])

# ---------- B: all 23 files, core columns, vs Day 1 parquet cache
files = [x for x in sorted(os.listdir(os.path.join(D, "bulk"))) if x.endswith(".parquet") and (not ONLY or x.replace(".parquet", ".csv") in ONLY)]
allch, per_file = [], []
for p in files:
    f = p.replace(".parquet", ".csv")
    a = pd.read_parquet(os.path.join(D, "bulk", p))
    b, lm = get(f)
    b = b[KEY + [c for c in COLS if c in b.columns]].rename(columns={"Balancing Authority": "ba", "UTC Time at End of Hour": "utc", **COLS})
    b["utc"] = pd.to_datetime(b["utc"], format="%m/%d/%Y %I:%M:%S %p")
    ch, rows = diff(a, b, ["ba", "utc"], list(COLS.values()))
    per_file.append({"file": f, "day2_last_modified": lm, **rows, "cells_changed": len(ch),
                     **{f"chg_{c}": int((ch.col == c).sum()) for c in COLS.values()}})
    print(per_file[-1]); allch.append(ch)
ch = pd.concat(allch, ignore_index=True); ch.to_parquet(os.path.join(OUT, ("s10b_bulk_changed_cells_" + ("rerun" if ONLY else "all") + ".parquet")))
pd.DataFrame(per_file).to_csv(os.path.join(OUT, ("s10b_bulk_diff_by_file" + ("_rerun" if ONLY else "") + ".csv")), index=False)
ch["month"] = ch.utc.dt.to_period("M").astype(str)
core = ch[ch.col.isin(["D", "DF", "NG", "TI"])]
by_ba = core.groupby("ba").agg(cells=("col", "size"), earliest_utc=("utc", "min"), latest_utc=("utc", "max"),
            vv=("kind", lambda s: (s == "value->value").sum()), median_abs_MW=("abs_delta", "median"), max_abs_MW=("abs_delta", "max"),
            median_pct=("pct_delta", "median")).sort_values("cells", ascending=False)
by_ba.to_csv(os.path.join(OUT, "s10b_bulk_diff_by_ba.csv"))
by_month = core.groupby(["month", "col"]).size().unstack(fill_value=0)
by_month.to_csv(os.path.join(OUT, "s10b_bulk_diff_by_month.csv"))
age_days = (pd.Timestamp("2026-11-26 22:14") - core.utc).dt.total_seconds() / 86400
res["B_all_files"] = {"files": len(files), "cells_changed_core": len(core), "by_col": core.col.value_counts().to_dict(),
    "by_kind": core.kind.value_counts().to_dict(), "earliest_changed_utc": str(core.utc.min()) if len(core) else None,
    "age_of_changed_hours_days_quantiles": age_days.quantile([0, .1, .5, .9, .99, 1]).round(1).to_dict() if len(core) else None,
    "pct_changed_older_than": {f">{d}d": round(100 * (age_days > d).mean(), 1) for d in (2, 7, 30, 90, 365)} if len(core) else None,
    "D_adj_cells_changed": int((ch.col == "D_adj").sum())}
print(json.dumps(res["B_all_files"], indent=1, default=str)); print(by_ba.head(25).to_string()); print(by_month.tail(30).to_string())
json.dump(res, open(os.path.join(OUT, "s10_bulk_diff" + ("_rerun" if ONLY else "") + ".json"), "w"), indent=1, default=str)
