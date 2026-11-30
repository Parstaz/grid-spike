# grid-spike — Day 1 results

Run window: 2026-11-26 22:00 UTC → 2026-11-28 20:40 UTC. The session was paused ~44 h in the middle; the EIA v2 data API was down (HTTP 504 on every data endpoint, from local and GitHub IPs) on 2026-11-26 and up again by 2026-11-27 18:53 UTC. Steps 3, 5 and 7 were therefore measured on **2026-11-28**.

## 1. BA inventory — `out/s1_ba_inventory.csv`
Source: BA list from API facets (83 respondents); stats from all 23 BALANCE bulk files (2015-07-01 → 2026-11-27); last timestamps cross-checked against the live 30-day API pull; timezone / gen-only / active flags merged from EIA's reference table.

| Item | Value |
|---|---|
| Respondents in API | 83 = 69 BAs + 14 regions (US48, NE, …; regions are API-only, not in BALANCE bulk) |
| BAs with D / with DF | 57 / 57 (every BA that reports D also reports DF) |
| Generation-only BAs (no D, no DF) | 12 per reference table (DEAA, GRID, GWA, SEPA, SIKE, YAD, …) |
| Stopped reporting D | AEC (2021-09), NSB (2020-01), OVEC (2018-12, bulk-only), WACM + WAUW (2026-04-01) |
| Started 2026-04-01 | SWPW, BHBA (SPP West reshuffle replaced WACM/WAUW) |
| ISNE | D missing 0.01 % of hours (since 2015); 0 zero/neg; 0 values >1.5× hist max |
| Worst quality | SEC 9.3 % zero/neg D; >1.5× max counts: WALC 71, PACE 62, PACW 58, SEC 53; PSEI 13 % missing over its history; SWPP DF 5.8 % missing last 365 d |

Definitions: "% missing" = missing hours within each series' own first→last span. "Hist max" for the 1.5× rule = max of EIA's *Adjusted* demand series (using the raw max would make the count 0 by definition). Last-365-day D missing figures include ~1 day of publication lag (~0.3 pp).

**10 largest BAs by mean D (last 365 d), all with DF:** PJM 99.3 GW, MISO 77.6, ERCO 58.2, SWPP 35.6, SOCO 28.3, CISO 27.0, TVA 20.3, NYIS 17.2, FPL 17.1, (ISNE 13.4), DUK 12.9. All < 1 % D missing last 365 d; DF < 0.6 % missing except SWPP (5.8 %).

## 2. Data volume
| Measure | Value |
|---|---|
| One six-month file (BALANCE 2026 Jan–Jun) | 260,590 rows × 65 cols, 62 BAs |
| CSV / gzip | 47.1 MB / 8.6 MB (served gzip on the wire; download 0.7 s) |
| Parquet, published wide layout | 9.9 MB snappy / 8.5 MB zstd |
| Parquet, D/DF/NG/TI only, long | 3.3 MB zstd (972k rows) |
| **Full history CSV (HEAD of every file, measured)** | BALANCE 931 MB · INTERCHANGE 2,389 MB · SUBREGION 442 MB (63 files) |
| **Full history D/DF/NG/TI, all BAs (built, measured)** | 6.35 M BA-hours → **55 MB** Parquet zstd wide (long layout: 23.3 M rows, 80 MB) |

Every bulk file — including 2015 — had Last-Modified = 2026-11-26 15:40 GMT: EIA regenerates the whole archive daily. The current half-year file runs to within ~1 day of real time.

## 3. API mechanics (2026-11-28, last 30 days + 3 days ahead, D+DF, all respondents)
| Measure | Value |
|---|---|
| Rows / respondents | 95,938 / 67 |
| Requests | 20 (page cap 5,000 rows; asking for 10,000 silently returns 5,000) |
| Total time | 10.2 s (median 0.50 s/request, max 0.55 s) |
| Throttling / errors | None on 2026-11-28. On 2026-11-26 every data request returned 504 after 60 s (multi-hour outage). |
| Timestamps | UTC confirmed: `hourly` periods (`2026-11-25T00`) match `local-hourly` periods (`2026-11-24T19-05`) value-for-value (19/19 overlapping hours). |
| BA timezone | `Time Zone` column in EIA930_Reference_Tables.xlsx (BAs sheet); the API's `local-hourly` frequency also returns an offset suffix. Note: `local-hourly` with a bare `T00` start returns HTTP 500. |
| Fallback found | Grid Monitor's internal `www.eia.gov/electricity/930-api/` returned the same D/DF (keyless, 1.3 s) **while v2 was down**. Undocumented; also exposes reported vs imputed values. |

## 4. DF timing (in progress — poll running)
| Snapshot (UTC) | Latest DF hour, ISNE/PJM/MISO | ERCO |
|---|---|---|
| 11-26 23:44 (gm API) | 11-27T05 (= end of 11-26 ET) | 11-27T06 |
| 11-27 18:53 | 11-28T05 | 11-28T06 |
| 11-28 10:15 | 11-28T05 (**op-day 11-28 DF not yet published at 05:15 ET**) | 11-28T06 |
| 11-28 18:53 | 11-29T05 (op-day 11-28 complete) | 11-29T06 |

Preliminary: **there was no DF for "tomorrow" or "the day after" at any snapshot.** EIA exposes DF only through the end of the current local day, and publishes it for operating day D during the morning of D. Bounds come from coarse snapshots; the 15-minute poll will narrow this.

GitHub cron finding: `cron: 7 * * * *` fired only **5 times in ~43 h** (8–10 h gaps). Replaced with a loop that polls every 15 min inside each run.

## 5. Revisions baseline
`out/s5_D_7d_day1.parquet`: 11,241 D values, 2026-11-21T20 → 2026-11-28T20 UTC, pulled 2026-11-28 20:29:20 UTC (3 requests).

## 6. Weather (Open-Meteo)
| Measure | Previous Runs API (day-ahead) | Historical API |
|---|---|---|
| Range requested | 2024-01-01 → 2026-11-26 (1,061 days) | 3 days (11-18 → 11-20) |
| **Day-ahead data actually starts** | **2024-01-19 12:00 UTC**; no gaps after that | n/a |
| Rows | 25,464 per city × 5 (444 leading nulls each) | 72 per city × 5 |
| HTTP requests | 1 (5 comma-separated locations) | 1 |
| Counted calls (`X-RateLimit-Cost` header) | **75.8** (documented formula predicts 379) | 5.0 |
| Time | 4.6 s | 0.5 s |
| Limit observed | 600 per 60 s window (header) | — |
| Day-ahead error vs archive | 1.1–1.7 °C mean absolute error per city | — |

Multi-location counting: each location is charged separately (5 cities → cost 5 for a short window); a long range costs more per location.

## 7. GitHub Actions (`spike-pull`, 3 runs on 2026-11-28)
| Run | Wall | Install deps | Pull | EIA requests / rows | Open-Meteo |
|---|---|---|---|---|---|
| 1 | 43 s | 11 s | 19 s | 2 / 7,109, 17.6 s | 200, 0.76 s, cost 5 |
| 2 | 39 s | 13 s | 13 s | 2 / 7,109, 11.8 s | 200, 0.51 s, cost 5 |
| 3 | 39 s | 11 s | 18 s | 2 / 7,109, 17.0 s | 200, 0.46 s, cost 5 |

Runner: ubuntu-latest = Ubuntu 26.04.1, 4 vCPU AMD EPYC 9V45, 15 GiB RAM, 145 GB disk (87 GB free). **EIA requests from GitHub IPs took 6–9 s each, versus ~0.5 s locally.** No 4xx/429 errors. An earlier run on 11-26 failed during the EIA outage.

## Not measured yet / caveats
- Step 4 first-appearance time: only bounded to an ~8.5 h window; 15-min data will resolve it on Day 2.
- Whether DF is revised after first appearance: needs Day 2.
- EIA v2 rate limit: never hit at this volume, so the real ceiling is unknown.
- GitHub cron reliability over weeks: only ~43 h observed.
