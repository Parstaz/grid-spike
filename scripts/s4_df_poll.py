"""Step 4: hourly snapshot of DF for ISNE + 3 large BAs from TWO sources (stdlib only, fast on Actions):
  v2  = documented api.eia.gov/v2 (needs key; was 504-ing on 2026-11-26)
  gm  = Grid Monitor's internal www.eia.gov/electricity/930-api (keyless, undocumented; also grabs D w/ reported/imputed)
Window: yesterday 00 UTC .. +4 days. Writes <outdir>/df_<pulledUTC>.csv (one row per source/BA/type/hour) and a poll_log line.
Failures are logged, never fatal: gaps in the poll are themselves a measurement."""
import os, sys, csv, json, time, urllib.request, urllib.parse, datetime as dt
BAS = ["ISNE", "PJM", "MISO", "ERCO"]
k = os.environ.get("EIA_API_KEY") or [l.split("=", 1)[1].strip() for l in open(os.path.expanduser("~/grid-spike/.env")) if l.startswith("EIA_API_KEY=")][0]
outdir = sys.argv[1] if len(sys.argv) > 1 else os.path.expanduser("~/grid-spike/out/df_poll"); os.makedirs(outdir, exist_ok=True)
now = dt.datetime.now(dt.timezone.utc); pulled = now.strftime("%Y-%m-%dT%H:%M:%SZ")
s, e = now - dt.timedelta(days=1), now + dt.timedelta(days=4)

def get(url, tries, timeout):
    t, err = time.time(), None
    for i in range(tries):
        try: return json.load(urllib.request.urlopen(url, timeout=timeout)), round(time.time() - t, 2), None
        except Exception as ex: err = repr(ex)[:200].replace(k, "***"); time.sleep(10 * (i + 1))
    return None, round(time.time() - t, 2), err

rows, log = [], {"pulled_at_utc": pulled}
q = [("api_key", k), ("frequency", "hourly"), ("data[0]", "value"), ("facets[type][]", "DF"), ("start", s.strftime("%Y-%m-%dT00")),
     ("end", e.strftime("%Y-%m-%dT00")), ("length", 5000)] + [("facets[respondent][]", b) for b in BAS]
j, sec, err = get("https://api.eia.gov/v2/electricity/rto/region-data/data/?" + urllib.parse.urlencode(q), 2, 75)
if j:
    for r in j["response"]["data"]: rows.append(["v2", r["respondent"], r["type"], r["period"], r["value"], "", ""])
log["v2"] = {"ok": j is not None, "seconds": sec, "error": err, "rows": len(j["response"]["data"]) if j else 0}

gq = [("type[0]", "DF"), ("type[1]", "D")] + [(f"respondent[{i}]", b) for i, b in enumerate(BAS)] + [
      ("start", s.strftime("%m%d%Y 00:00:00")), ("end", e.strftime("%m%d%Y 00:00:00")), ("frequency", "hourly"), ("timezone", "UTC"), ("limit", 10000), ("offset", 0)]
j, sec, err = get("https://www.eia.gov/electricity/930-api/region_data/series_data?" + urllib.parse.urlencode(gq), 3, 60)
n = 0
if j:
    for ser in j[0]["data"]:
        v = ser["VALUES"]
        for i, d in enumerate(v["DATES"]):
            ts = dt.datetime.strptime(d, "%m/%d/%Y %H:%M:%S").strftime("%Y-%m-%dT%H")
            rows.append(["gm", ser["RESPONDENT_ID"], ser["TYPE_ID"], ts, v["DATA"][i], (v.get("DATA_REPORTED") or [None] * len(v["DATES"]))[i], (v.get("DATA_IMPUTED") or [None] * len(v["DATES"]))[i]]); n += 1
log["gm"] = {"ok": j is not None, "seconds": sec, "error": err, "rows": n}
for src in ("v2", "gm"):
    log[src]["max_DF_period_by_ba"] = {b: max([r[3] for r in rows if r[0] == src and r[1] == b and r[2] == "DF" and r[4] is not None], default=None) for b in BAS}

if rows:
    with open(os.path.join(outdir, f"df_{now:%Y%m%dT%H%M%S}Z.csv"), "w", newline="") as f:
        w = csv.writer(f); w.writerow(["pulled_at_utc", "source", "respondent", "type", "period_utc", "value", "reported", "imputed"])
        for r in rows: w.writerow([pulled] + r)
with open(os.path.join(outdir, "poll_log.jsonl"), "a") as f: f.write(json.dumps(log) + "\n")
print(json.dumps(log))
