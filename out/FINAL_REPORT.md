# grid-spike — final viability report

Measured 2026-11-26 → 2026-12-04. The session paused twice (about 44 h and about 4 days), so dates below are exact rather than "Day 1 / Day 2". Every number was measured unless it is marked otherwise. Scripts are in `scripts/`; raw outputs are in `out/`. Day 1 detail: `out/DAY1_REPORT.md`.

## 1. BA inventory — `out/s1_ba_inventory.csv`
| | |
|---|---|
| Respondents | 83 = 69 BAs + 14 regions (regions are API-only) |
| BAs with D / DF | 57 / 57: every BA with D also has DF |
| Generation-only (no D/DF) | 12 (reference table) |
| Stopped reporting | AEC 2021-09, NSB 2020-01, OVEC 2018-12, WACM + WAUW 2026-04-01 |
| New 2026-04-01 | SWPW, BHBA (replaced WACM/WAUW) |
| Target BAs (top 10 by load + ISNE) | PJM, MISO, ERCO, SWPP, SOCO, CISO, TVA, NYIS, FPL, DUK, ISNE: all have D and DF; D missing < 1 % last 365 d; DF < 0.6 % except SWPP 5.8 % |
| Worst quality | SEC 9.3 % zero/neg D; >1.5× max: WALC 71, PACE 62, PACW 58, SEC 53 |

## 2. Data volume
| | |
|---|---|
| One six-month file | 260,590 rows; 47.1 MB CSV / 8.6 MB gzip / 8.5 MB Parquet zstd |
| Full history CSV (every file measured) | BALANCE 931 MB, INTERCHANGE 2.39 GB, SUBREGION 0.44 GB |
| **Full history D/DF/NG/TI, all BAs, Parquet** | **55 MB** (6.35 M BA-hours, 2015-07 → 2026-11); growth ≈ 5 MB/yr (estimated from that) |

## 3. API mechanics
| | |
|---|---|
| 30 days D+DF, all respondents | 95,938 rows, 20 requests, 10.2 s, no errors or throttling |
| Page cap | 5,000 rows (asking for more is silently capped) |
| Outage | v2 data endpoints returned 504 on every request for ≥ 19 h (2026-11-26 23:00 → recovered before 11-27 18:53 UTC), from local and GitHub IPs |
| Fallback | Grid Monitor internal API (`www.eia.gov/electricity/930-api/`) served the same data, keyless, during the outage |
| Timestamps | UTC, **hour-ending**; `hourly` = `local-hourly` value-for-value |
| BA timezone | `Time Zone` column of EIA930_Reference_Tables.xlsx (note: MISO = Eastern) |

## 4 + 9. DF timing and revisions (ISNE, PJM, MISO, ERCO) — `out/s11_df_timing.csv`, `out/s11_df_revision_events.csv`
When full 24 h DF for operating day D was first present (ET; ERCO local = ET − 1 h):

| Op day | Last seen absent | First seen complete (all 24 h) | Bracket | BAs |
|---|---|---|---|---|
| Nov 27 (Fri) | Nov 26 18:44 ET | Nov 27 13:53 ET | 19 h (a poll failed during the outage) | all 4 |
| Nov 28 (Sat) | Nov 28 05:15 ET | Nov 28 13:53 ET | 8.6 h | all 4 |
| Nov 29 (Sun) | Nov 29 08:15 ET (v2) / 03:33 ET (Grid Monitor) | **08:31 ET (v2) / 08:15 ET (Grid Monitor)**; ERCO 07:15–07:31 CST | 16 min | all 4 |
| Nov 30 | absent at the last poll (Nov 29 19:56 ET) | — | — | all 4 |

- **No DF was ever available the day before.** On all three days it appeared on the operating day itself, all 24 hours at once (0 hours present at the last empty snapshot), at the same moment for all four BAs. Earliest observed: **08:15 ET on the operating day**.
- **Revisions:** only ISNE in the poll. On the evening of the operating day it overwrites DF for hours already past:

| Op day | Seen at (ET) | Hours changed | Max change | Source |
|---|---|---|---|---|
| Nov 26 | between Nov 26 and Nov 29 | 23 | 520 MW | bulk diff |
| Nov 27 | Nov 27 20:55 | 8 | 950 MW (7.8 %) | v2 |
| Nov 28 | Nov 28 17:53 | 7 | 900 MW (7.8 %) | v2 + Grid Monitor |

PJM, MISO and ERCO: 0 revisions. The bulk diff shows similar same-day DF rewrites for FPL, AECI, BPAT and PSEI, and multi-day rewrites for SOCO (up to 2,557 MW), IPCO and PNM.

### df-poll scheduler reliability — `out/s11_poll_reliability.json`
| Mode | Expected | Actual | Gaps |
|---|---|---|---|
| Cron hourly (`7 * * * *`), 11-26 23:34 → 11-28 20:07 | 45 fires | **5 (11 %)** | 7.0–10.7 h |
| Cron every 2 h (`7 */2 * * *`), 11-28 20:07 → 11-30 00:45 | 14 fires | **3 (21 %)** | 1.1–4.7 h between runs |
| 15-min loop inside each run (same window) | 115 polls | **82 (71 %)** | median 15.1 min, p90 15.3 min, max **4.7 h** |
| Whole poll | — | 90 attempts, 2 failed (EIA outage) | longest gap **10.65 h** |

## 5 + 8. Revisions to D
**API, same 7-day window** (baseline 2026-11-28 20:29 UTC, re-pulled 2026-11-30 17:35 UTC): 779 of 11,241 values changed (6.9 %), plus 76 empty hours filled in. 38 respondents (28 BAs + 10 regions); BA-level median change is 28 MW (0.71 %).

| Age of the hour at baseline | Changed values | Respondents |
|---|---|---|
| ≤ 6 h | 222 | 67 |
| 6–24 h | 303 | 31 |
| 24–48 h | 135 | 11 |
| 2–7 days | 195 | 9 (SOCO + SE/US48 regions, SPA, CENT, PACE, PSEI, PACW, NW) |

Target BAs: ISNE, PJM, ERCO, SWPP, CISO and NYIS had **0** changes. MISO, TVA, FPL and DUK changed only hours less than 23 h old (MISO up to 5,077 MW). **SOCO revised the whole week**, up to 10,233 MW (75 %).

**Bulk files** (Day 1 copy from 2026-11-26 22:14 UTC; re-downloaded versions dated Nov 29 for 21 files and Dec 4 for the last 2):

| Files | Cells compared | Changed |
|---|---|---|
| 2026 Jan–Jun, all 65 columns (the file from step 2) | 15.4 M | **0** |
| 2015-H2 … 2025-H2, 21 files, D/DF/NG/TI/D_adj | ~5.9 M rows | **0** |
| 2026 Jul–Dec | 214k rows | 6,046 core cells (65 % empty → filled, 35 % value edits) |

The earliest revised hour was 2026-10-15 (IPCO), **42 days** before Day 1. 95 % of revisions were within 30 days and none were older than 90 days. Every file's Last-Modified date changes daily even when nothing in it changes. The bulk files lag the API by about a day, and the in-progress day is empty.

## 6. Weather (Open-Meteo)
| | Previous Runs (day-ahead) | Historical |
|---|---|---|
| Data starts | **2024-01-19 12:00 UTC** (nothing earlier; no gaps after) | — |
| 5 cities, 2024-01-01 → 2026-11-26 | 1 HTTP request, 4.6 s, 25,464 rows per city, cost **75.8** (header) | — |
| 5 cities, 3 days | 0.5 s, cost 5 | 0.5 s, cost 5, 72 rows per city |
| Limit seen | 600 per 60 s (header) | |
| Day-ahead error vs archive | 1.1–1.7 °C MAE | |

Multi-location requests are charged per location. The documented formula overstated the long-range cost by 5×.

## 7. GitHub Actions (`spike-pull`, 3 runs)
Wall time 39–43 s (11–13 s pip install; EIA 2 requests in 11.8–17.6 s; Open-Meteo 0.5–0.8 s). Runner: Ubuntu 26.04, 4 vCPU AMD EPYC 9V45, 15 GiB RAM. **EIA requests took 6–9 s from GitHub versus 0.5 s locally.** No 4xx/429 responses. One run on 11-26 failed during the EIA outage.

---

## Design decisions the numbers force

1. **Benchmark = DF snapshot captured on the operating day, not EIA's final DF.** DF for day D appears around 08:15–08:31 ET on D, so it cannot be compared before D. ISNE (and FPL, AECI, BPAT, PSEI) overwrite past hours that evening, by up to 7.8 %. Capture DF once between about 08:45 and 17:00 ET on D, freeze it, and score against the frozen copy.
2. **Forecast cutoff: freeze your forecast for D on D-1** (for example 12:00 ET), using Open-Meteo `previous_day1` temperatures. That is the information a real day-ahead forecaster would have. Latest actuals at cutoff come from the API, which lags about 1 h; the bulk files lag about 1 day.
3. **Ingestion: bulk once, API daily, re-fetch the trailing 45 days.** Backfill history from the 23 bulk files (55 MB). Each day, pull the trailing ~45 days from the API (about 30 requests, or re-download only the current half-year bulk file). That window covers every revision observed (max 42 days). Never re-pull older halves; they didn't change.
4. **Score actuals only after they settle.** For most target BAs, D is final within about 24 h. **SOCO** rewrites a whole week, up to 10 GW, so score SOCO with an 8-day delay or drop it. Write scores against the actuals as of the scoring date, and re-score after 45 days if you want final numbers.
5. **BA set: ISNE + PJM, MISO, ERCO, SWPP, SOCO, CISO, TVA, NYIS, FPL, DUK.** All are usable. Flag SWPP (5.8 % DF missing) and SOCO (revisions). Exclude anything touched by the 2026-04-01 western reshuffle (WACM, WAUW, BHBA, SWPW) and all stopped or generation-only BAs.
6. **Storage is not a constraint.** About 55 MB of history plus about 5 MB/yr fits any free object-storage tier many times over. Use wide Parquet with zstd; the long layout is 45 % larger.
7. **Weather budget.** Day-ahead training data only exists from 2024-01-19, so there are about 2.9 years to train on. Each location costs about 15 calls for the full backfill and 1 call per daily run. At 5 cities × 11 BAs ≈ 55 locations, the backfill is about 830 calls, which exceeds the 600-per-minute limit: split it across 2+ minutes. Daily runs are about 55 calls.
8. **Don't trust GitHub cron timing.** Scheduled fires landed 11–21 % of the time, with gaps up to 10.7 h. Use several cron triggers spread across each window, and make every job "do it if not already done today". For the DF capture window (about 9 h), schedule at least 4 triggers. Keep `workflow_dispatch` for manual reruns.
9. **Plan for EIA outages of a day or more.** The v2 API was down ≥ 19 h. Make every step idempotent and catch up on the next run. Keep the Grid Monitor API as a fallback for DF capture, and treat it as unofficial.
10. **Time handling.** Store UTC hour-ending. Operating day = local date of (period − 1 h), using the reference-table timezone per BA (MISO is Eastern). DST days have 23 or 25 hours.

## Could not measure
- DF timing on ordinary weekdays: all three operating days were in Thanksgiving week (Fri/Sat/Sun). Only Nov 29 is bracketed tightly (16 min).
- DF timing for BAs other than the 4 polled.
- Whether ISNE overwrote DF on Nov 29: the poll ended at 19:56 ET, possibly before the overwrite.
- When BAs actually produce DF, as opposed to when EIA publishes it.
- EIA's v2 rate limit (never hit); Open-Meteo daily and monthly limits (only the per-minute header was seen).
- GitHub scheduler behaviour beyond about 3 days, or on an older or more active repo.
- Revisions older than the 8-day comparison window, such as annual EIA reprocessing.
