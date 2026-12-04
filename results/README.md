# Results, paper 2

Run on Fri Dec 4, 2026 (UTC) from commit 9faec1e, every part from the same commit (`run_record_*.json` holds the configuration, the seeds and the SHA-256 of every input). The first run, on Thu Dec 3, 2026 from commit ca619b3, gave the same primary, grid and hour results byte for byte and the same 27 sensitivity rows; this run adds the forecast row of deviation 10. The primary analysis holds 86 events and 252 event-home instances, the count fixed in `docs/counts.md` before any run. Every result is posted, whatever it shows.

## Primary tests (section 8)

Each policy against the nearest-region policy on the same events, primary scenario. Carbon saved is a share of the nearest-region carbon; exposure is the difference in the share of instances whose first destination was in the impaired set. Family-wise alpha 0.05, Holm correction.

| Policy | Outcome | Events with a difference | Mean difference (95% bootstrap interval) | Hodges-Lehmann (interval) | Rank-biserial | p | Holm p | Rejected |
|---|---|---|---|---|---|---|---|---|
| Lowest-carbon | carbon | 79 of 86 | 48.7 (38.2 to 57.9) | 54.1 (44.6 to 64.5) | 0.87 | below 0.001 | below 0.001 | yes |
| Lowest-carbon | exposure | 22 of 86 | 1.3 (-3.7 to 6.4) |  |  | 0.523 | 1.000 | no |
| Budget-bounded (primary setting) | carbon | 70 of 86 | 34.5 (24.7 to 43.6) | 38.5 (28.3 to 44.6) | 0.83 | below 0.001 | below 0.001 | yes |
| Budget-bounded (primary setting) | exposure | 20 of 86 | -0.6 (-5.2 to 3.8) |  |  | 0.824 | 1.000 | no |

Carbon figures are percent of the nearest-region carbon; exposure figures are percentage points.

## Every scenario (sections 6 and 7)

Event means against the nearest-region policy. Recovery-time cost and unavailable minutes are not tested. The error budget is 0.05 percent of an average month, 21.9 minutes.

| Scenario | Policy | Carbon saved, % | kg CO2eq saved per MW | Exposure, points | Recovery-time cost, min | Unavailable, min | Within budget, % of events |
|---|---|---|---|---|---|---|---|
| primary | Lowest-carbon | 48.7 | 2404 | +1.3 | 0.52 | 42.1 | 74.4 |
| primary | Budget-bounded (primary setting) | 34.5 | 1923 | -0.6 | 0.38 | 41.9 | 76.7 |
| primary | Random | -59.1 | 127 | +0.9 | -0.21 | 41.3 | 73.3 |
| primary | Oracle | 54.4 | 2619 | -10.7 | -1.69 | 39.9 | 95.3 |
| headroom_half_elsewhere | Lowest-carbon | 50.1 | 2416 | +1.3 | 5.80 | 48.6 | 15.1 |
| headroom_half_elsewhere | Budget-bounded (primary setting) | 0.0 | 0 | +0.0 | 0.00 | 42.8 | 74.4 |
| headroom_half_elsewhere | Random | -58.2 | 131 | +0.9 | 4.56 | 47.4 | 10.5 |
| headroom_half_elsewhere | Oracle | 54.3 | 2618 | -10.7 | 2.13 | 45.0 | 25.6 |
| replica_nearest_only | Lowest-carbon | 54.6 | 2502 | +1.3 | 47.90 | 100.8 | 9.3 |
| replica_nearest_only | Budget-bounded (primary setting) | 4.9 | 705 | +0.0 | 0.06 | 53.0 | 74.4 |
| replica_nearest_only | Random | -45.2 | 278 | +0.2 | 44.89 | 97.8 | 5.8 |
| replica_nearest_only | Oracle | 53.9 | 2609 | -10.7 | 35.09 | 88.0 | 15.1 |
| diurnal_load | Lowest-carbon | 49.1 | 2427 | +1.3 | 0.52 | 42.1 | 74.4 |
| diurnal_load | Budget-bounded (primary setting) | 34.8 | 1948 | -0.6 | 0.38 | 41.9 | 76.7 |
| diurnal_load | Random | -58.7 | 159 | +0.9 | -0.21 | 41.3 | 73.3 |
| diurnal_load | Oracle | 54.4 | 2635 | -10.7 | -1.69 | 39.9 | 95.3 |
| oracle_forecast | Lowest-carbon | 49.6 | 2474 | +2.5 | 0.62 | 42.2 | 70.9 |
| oracle_forecast | Budget-bounded (primary setting) | 36.0 | 2012 | +0.6 | 0.48 | 42.0 | 75.6 |
| oracle_forecast | Random | -59.1 | 127 | +0.9 | -0.21 | 41.3 | 73.3 |
| oracle_forecast | Oracle | 54.4 | 2619 | -10.7 | -1.69 | 39.9 | 95.3 |

Nearest-region carbon per outage hour, primary scenario: 432 kg CO2eq per MW. Decision regret of the lowest-carbon policy (persistence choice against the oracle-forecast choice): 47.0 kg CO2eq per MW per instance on average.

A note on the random policy: its mean carbon saved is negative as a share and positive in kilograms, because the share is large and negative on events whose nearest region runs on very clean power.

## RQ3: the budget-bounded grid

An event is within budget when none of its instances needed a second failover and its recovery-time cost is at most 2 minutes. Share of events within budget and mean carbon saved, for each of the 60 settings, are in `grid.json`.

| Scenario | Settings with at least 95% within budget and a saving above zero | Highest share within budget, % | Its carbon saved, % |
|---|---|---|---|
| primary | 0 of 60 | 76.7 | 34.5 |
| headroom_half_elsewhere | 0 of 60 | 74.4 | 2.0 |
| replica_nearest_only | 0 of 60 | 74.4 | 5.2 |
| diurnal_load | 0 of 60 | 76.7 | 34.8 |
| oracle_forecast | 0 of 60 | 75.6 | 36.0 |

No setting reaches 95 percent in any scenario. The nearest-region policy itself keeps 64 of 86 events (74.4 percent) free of a second failover in the primary scenario: the other events impair its first choice too, and no policy but the oracle sees other regions' impairment. The oracle reaches 95.3 percent.

## Sensitivity runs (section 8, deviations 5 to 7 and 10)

Primary scenario, each change alone. None replaces a primary result.

| Run | Events | Lowest-carbon saved, % | Budget-bounded saved, % | Lowest-carbon exposure, points | Budget-bounded exposure, points |
|---|---|---|---|---|---|
| detection=1 | 86 | 46.6 | 32.7 | +1.3 | -0.6 |
| detection=15 | 86 | 51.6 | 37.0 | +1.3 | -0.6 |
| steering=0.5 | 86 | 48.5 | 34.3 | +1.3 | -0.6 |
| steering=5 | 86 | 49.9 | 35.5 | +1.3 | -0.6 |
| promotion=1 | 86 | 48.3 | 34.1 | +1.3 | -0.6 |
| promotion=10 | 86 | 50.7 | 36.2 | +1.3 | -0.6 |
| restore=30 | 86 | 48.7 | 34.5 | +1.3 | -0.6 |
| restore=240 | 86 | 48.7 | 34.5 | +1.3 | -0.6 |
| scale_round=1 | 86 | 48.7 | 34.5 | +1.3 | -0.6 |
| scale_round=10 | 86 | 48.7 | 34.5 | +1.3 | -0.6 |
| pue=1.1 | 86 | 48.7 | 34.5 | +1.3 | -0.6 |
| pue=1.5 | 86 | 48.7 | 34.5 | +1.3 | -0.6 |
| route=1.2 | 86 | 60.7 | 47.1 | +1.5 | -0.6 |
| route=2 | 86 | 46.5 | 33.0 | +1.0 | +0.1 |
| bound_ms=30 | 86 | 26.7 | 24.5 | -0.3 | -0.4 |
| bound_ms=80 | 86 | 60.7 | 47.1 | +1.5 | -0.6 |
| avoid_started | 86 | 53.5 | 38.8 | +0.0 | +0.0 |
| two_or_more_services | 62 | 49.0 | 36.1 | +0.3 | -0.9 |
| correlated_only | 45 | 39.4 | 27.3 | +2.5 | -1.1 |
| isolated_only | 41 | 58.9 | 42.4 | +0.0 | +0.0 |
| window_24h_or_less | 75 | 52.2 | 37.0 | +2.1 | +0.1 |
| without_report_79 | 85 | 48.2 | 33.8 | +1.9 | +0.0 |
| minimum_duration=15 | 87 | 48.4 | 34.3 | +1.3 | -0.6 |
| minimum_duration=60 | 82 | 48.8 | 33.6 | +0.6 | -1.4 |
| factors_standard | 86 | 48.7 | 34.5 | +1.3 | -0.6 |
| factors_assumed_11 | 86 | 51.5 | 37.6 | +0.5 | -1.3 |
| factors_assumed_820 | 86 | 47.8 | 33.5 | +0.9 | -0.9 |
| neso_forecast | 86 | 48.7 | 34.5 | +1.3 | -0.6 |

The factor runs use carbon tables rebuilt from the sources on 2026-12-04 (UTC) for the 13,171 hours the instances read (`ci_variant_check.json`). With the frozen factors, 13,147 of those hours equal the released table and 24 differ (largest 117.2 gCO2eq/kWh), all in European data of September and October 2026 that the source has revised since; the standard row is the baseline for the two factor rows. Restore and scale-up have no effect in the primary scenario (deviation 6); PUE scales every policy alike, so the shares do not move.

The forecast run (`neso_forecast`, sections 3.2 and 5, deviation 10) gives a candidate in Great Britain NESO's published forecast for the hour of the decision; every other candidate keeps persistence. 103 of the 252 instances (38 of the 86 events) have such a candidate. The first choice differs from the persistence run in 0 instances for the lowest-carbon policy and 0 for the budget-bounded policy; a later choice differs in 13 and 13. Over the 732 hours read (0 missing), NESO's forecast averages 164.2 gCO2/kWh on NESO's own method, against 232.2 gCO2eq/kWh for this study's signal over the same hours (`neso_forecast_check.json`).

## Hour analysis (section 8)

Each of the 86 events replayed at every hourly start of its own year (723,687 replays, 30,225 hours skipped for missing carbon data). The lowest-carbon policy's year-average saving is above zero for 81 of 86 events; the budget-bounded policy's for 74 of 86. Per event: `hours.json`.

## Files

`primary.json`, `primary_instances.csv` (every policy on every instance in every scenario), `grid.json`, `sensitivity.json`, `hours.json`, `ci_standard.csv.gz`, `ci_assumed_11.csv.gz`, `ci_assumed_820.csv.gz`, `ci_variant_check.json`, `neso_forecast.csv.gz` (hourly means of NESO's published forecast, CC BY 4.0, National Energy System Operator), `neso_forecast_check.json`, and one `run_record_<part>.json` per part. Rebuild: `python -m cfo.run_sim results --part primary` (then `grid`, `hours`; `python -m cfo.ci_variant results data/eia` and `python -m cfo.neso_forecast results` before `sensitivity`).
