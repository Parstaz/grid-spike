"""Day 2: DF timing per BA/operating day + df-poll scheduler reliability, from the frozen df-poll branch export.
Convention: EIA hourly periods are hour-ENDING UTC, so local operating day of period p = date(local(p - 1h))."""
import os, glob, json, pandas as pd, numpy as np
ROOT = os.path.expanduser("~/grid-spike"); P = os.path.join(ROOT, "data", "dfpoll"); OUT = os.path.join(ROOT, "out")
TZ = {"ISNE": "America/New_York", "PJM": "America/New_York", "MISO": "America/New_York", "ERCO": "America/Chicago"}  # per EIA reference table: MISO = Eastern
ref = pd.read_csv(os.path.join(OUT, "s3_ba_reference_table.csv")).set_index("BA Code")["Time Zone"]
assert all(ref[b] == ("Central" if b == "ERCO" else "Eastern") for b in TZ), ref[list(TZ)]

# ---------- load snapshots (old single-source files have no 'source'/'type' columns -> v2 DF)
fr = []
for f in sorted(glob.glob(os.path.join(P, "snapshots", "df_*.csv"))):
    d = pd.read_csv(f)
    if "source" not in d: d["source"], d["type"] = "v2", "DF"
    fr.append(d)
s = pd.concat(fr, ignore_index=True); s = s[s["type"] == "DF"].copy()
s["pulled"] = pd.to_datetime(s.pulled_at_utc, utc=True); s["period"] = pd.to_datetime(s.period_utc, format="%Y-%m-%dT%H", utc=True)
s["value"] = pd.to_numeric(s.value, errors="coerce")
s["opday"] = [ (p - pd.Timedelta("1h")).tz_convert(TZ[b]).date() for p, b in zip(s.period, s.respondent)]
log = pd.read_json(os.path.join(P, "snapshots", "poll_log.jsonl"), lines=True)
log["t"] = pd.to_datetime(log.pulled_at_utc, utc=True)
def ok(r, src):
    if "FAILED" in r and isinstance(r["FAILED"], str): return False
    if src in r and isinstance(r[src], dict): return bool(r[src].get("ok"))
    return src == "v2"  # old-format success line
polls = {src: sorted(log.loc[[ok(r, src) for _, r in log.iterrows()], "t"]) for src in ("v2", "gm")}

# ---------- DF timing: for each source/BA/opday, bracket when it became complete (24 hrs, or 23/25 on DST days)
rows = []
for (src, ba), g in s.groupby(["source", "respondent"]):
    snaps = sorted(g.pulled.unique()); tz = TZ[ba]
    for od in sorted(g.opday.unique()):
        start = pd.Timestamp(od).tz_localize(tz) ; need = int(((start + pd.Timedelta("1D")).tz_localize(None) - start.tz_localize(None)).total_seconds() // 3600)
        need = len(pd.date_range(start, pd.Timestamp(od + pd.Timedelta(days=1)).tz_localize(tz), freq="h", inclusive="left"))
        st = []
        for t in snaps:
            x = g[(g.pulled == t) & (g.opday == od)]
            st.append((t, int(x.value.notna().sum()), x.set_index("period").value))
        n = [c for _, c, _ in st]
        if max(n) < need: rows.append({"source": src, "ba": ba, "opday": od, "status": f"never complete (max {max(n)}/{need})"}); continue
        i = next(k for k, c in enumerate(n) if c >= need)
        if i == 0:
            rows.append({"source": src, "ba": ba, "opday": od, "status": "complete at first snapshot (left-censored)", "complete_by_utc": st[0][0]}); continue
        # last snapshot strictly before i where incomplete
        lo, hi = st[i - 1][0], st[i][0]
        first_any = next((t for t, c, _ in st if c > 0), None)
        base = st[i][2]; later = [(t, v) for t, c, v in st[i + 1:] if c >= need]
        diffs = [(t, (v.reindex(base.index) - base).abs()) for t, v in later]
        nrev = sum(1 for _, d in diffs if (d > 0).any())
        maxd = max([d.max() for _, d in diffs], default=0.0)
        rows.append({"source": src, "ba": ba, "opday": od, "status": "bracketed", "hours_needed": need,
                     "incomplete_at_utc": lo, "complete_at_utc": hi, "bracket_h": round((hi - lo).total_seconds() / 3600, 2),
                     "hours_present_at_incomplete": st[i - 1][1], "first_any_hour_seen_utc": first_any,
                     "later_complete_snapshots": len(later), "later_snapshots_with_changes": nrev, "max_abs_change_MW": maxd})
t = pd.DataFrame(rows)
def fmt(ts, tz): return ts.tz_convert(tz).strftime("%m-%d %H:%M %Z") if pd.notna(ts) else ""
for c in ("incomplete_at_utc", "complete_at_utc", "complete_by_utc", "first_any_hour_seen_utc"):
    if c in t:
        t[c.replace("_utc", "_local")] = [fmt(x, TZ[b]) for x, b in zip(t[c], t.ba)]
        t[c.replace("_utc", "_ET")] = [fmt(x, "America/New_York") for x in t[c]]
t.to_csv(os.path.join(OUT, "s11_df_timing.csv"), index=False)
show = ["source", "ba", "opday", "status", "incomplete_at_ET", "complete_at_ET", "complete_at_local", "bracket_h", "hours_present_at_incomplete", "later_complete_snapshots", "later_snapshots_with_changes", "max_abs_change_MW"]
print(t[[c for c in show if c in t]].to_string(index=False))

# ---------- earliest observed completion per BA across op days, as hours relative to local midnight starting the op day
b = t[t.status == "bracketed"].copy()
b["complete_h_after_opday_start"] = [((hi.tz_convert(TZ[ba]).tz_localize(None) - pd.Timestamp(od)).total_seconds() / 3600) for hi, ba, od in zip(b.complete_at_utc, b.ba, b.opday)]
b["incomplete_h_after_opday_start"] = [((lo.tz_convert(TZ[ba]).tz_localize(None) - pd.Timestamp(od)).total_seconds() / 3600) for lo, ba, od in zip(b.incomplete_at_utc, b.ba, b.opday)]
summ = b.groupby(["source", "ba"]).agg(opdays=("opday", "nunique"), latest_still_incomplete_h=("incomplete_h_after_opday_start", "max"),
                                       earliest_complete_h=("complete_h_after_opday_start", "min"), any_revision=("later_snapshots_with_changes", "sum"),
                                       max_rev_MW=("max_abs_change_MW", "max"))
print("\nHours after local midnight that STARTS the operating day (negative = day before):\n", summ.round(2).to_string())

# ---------- scheduler reliability
runs = pd.read_json(os.path.join(P, "runs.jsonl"), lines=True); runs["t"] = pd.to_datetime(runs.started_utc, utc=True)
allt = sorted(log.t); gaps = pd.Series(np.diff(allt)).dt.total_seconds() / 60
okt = polls["v2"]; okgaps = pd.Series(np.diff(okt)).dt.total_seconds() / 60
P1 = (pd.Timestamp("2026-11-26T23:34:37Z"), pd.Timestamp("2026-11-28T20:07:40Z"))   # hourly cron 7 * * * *
P2 = (pd.Timestamp("2026-11-28T20:07:40Z"), pd.Timestamp("2026-11-30T00:44:50Z"))   # 2-hourly cron + 15-min loop
exp1 = len(pd.date_range(P1[0].ceil("h") + pd.Timedelta("7min"), P1[1], freq="h"))
exp2 = len([x for x in pd.date_range(P2[0].ceil("h") + pd.Timedelta("7min"), P2[1], freq="h") if x.hour % 2 == 0])
sch = runs[runs.event == "schedule"]
p2polls = [x for x in allt if P2[0] <= x <= P2[1]]
rel = {"phase1_hourly_cron": {"window": [str(P1[0]), str(P1[1])], "expected_fires": exp1, "actual_scheduled_fires": int(((sch.t >= P1[0]) & (sch.t < P1[1])).sum()),
          "fire_times": [str(x) for x in sch.t[(sch.t >= P1[0]) & (sch.t < P1[1])]]},
       "phase2_2h_cron_plus_15min_loop": {"window": [str(P2[0]), str(P2[1])], "expected_cron_fires": exp2,
          "actual_scheduled_fires": int(((sch.t >= P2[0]) & (sch.t <= P2[1])).sum()), "fire_times": [str(x) for x in sch.t[(sch.t >= P2[0]) & (sch.t <= P2[1])]],
          "expected_polls_at_15min": int((P2[1] - P2[0]).total_seconds() // 900) + 1, "actual_polls": len(p2polls),
          "longest_gap_min": round(pd.Series(np.diff(p2polls)).dt.total_seconds().max() / 60, 1)},
       "all_poll_attempts": len(allt), "failed_v2": len(allt) - len(polls["v2"]), "gm_ok": len(polls["gm"]),
       "longest_gap_between_any_polls_min": round(gaps.max(), 1), "longest_gap_between_successful_v2_snapshots_min": round(okgaps.max(), 1),
       "gap_quantiles_min_phase2": pd.Series(np.diff(p2polls)).dt.total_seconds().div(60).quantile([.5, .9, .99, 1]).round(1).to_dict(),
       "top_gaps": [(str(allt[i]), str(allt[i + 1]), round(gaps[i] / 60, 2)) for i in gaps.sort_values(ascending=False).index[:6]]}
print(json.dumps(rel, indent=1, default=str)); json.dump({"reliability": rel}, open(os.path.join(OUT, "s11_poll_reliability.json"), "w"), indent=1, default=str)
summ.to_csv(os.path.join(OUT, "s11_df_timing_summary.csv"))

# ---------- revision EVENTS (fix): consecutive-snapshot diffs on hours present in both; ignores window-edge truncation
ev = []
for (src, ba, od), g in s.groupby(["source", "respondent", "opday"]):
    p = g.pivot_table(index="pulled", columns="period", values="value").sort_index()
    for i in range(1, len(p)):
        a, b2 = p.iloc[i - 1], p.iloc[i]; both = a.notna() & b2.notna()
        d = (b2[both] - a[both]).abs(); d = d[d > 0]
        if len(d):
            ev.append({"source": src, "ba": ba, "opday": od, "seen_at_utc": p.index[i], "seen_at_ET": p.index[i].tz_convert("America/New_York").strftime("%m-%d %H:%M"),
                       "prev_snapshot_utc": p.index[i - 1], "hours_changed": len(d), "changed_periods_utc": ",".join(x.strftime("%dT%H") for x in d.index),
                       "max_abs_MW": d.max(), "max_pct": round(100 * (d / a[d.index].abs()).max(), 2),
                       "hours_already_past": int((d.index < p.index[i]).sum())})
ev = pd.DataFrame(ev); ev.to_csv(os.path.join(OUT, "s11_df_revision_events.csv"), index=False)
print("\nDF REVISION EVENTS:"); print(ev.drop(columns=["prev_snapshot_utc"]).to_string(index=False) if len(ev) else "none")
cov = s.groupby(["source", "respondent", "opday"]).pulled.agg(["min", "max", "nunique"]); print("\nsnapshot coverage per op day:\n", cov.to_string())
