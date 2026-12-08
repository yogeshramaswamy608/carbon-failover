# Deviations from the preregistration

Every change to `docs/preregistration.md`, `docs/event_codebook.md`, `docs/coding_prompt.md` or `src/cfo/factors.py` after the freeze is listed here before the run it affects: its date, what changed, why, and its effect on the results.

## Deviation 1, Mon Nov 16, 2026: two Energy-Charts labels added to `src/cfo/factors.py`

What changed: the Energy-Charts public power series of Italy (from 2024) and Spain carry two labels that `src/cfo/factors.py` did not hold when it was frozen: "Battery" and "Battery Consumption". As section 3.2 of the preregistration requires, the build stopped on the first of them. "Battery" now maps to `battery`, which is storage output and is excluded, and "Battery Consumption" is listed with the series that are not generation, beside "Hydro pumped storage consumption". No factor value changed and no value was added.

Why: section 3.2 already excludes storage output and counts only generation, so the two labels take the treatment the frozen rules give them. The labels were absent from the series read on Mon Nov 16, 2026 before the freeze, which covered other countries and periods.

Effect on the results: none on any zone or hour without battery data. Where batteries ran, their discharge is left out of the intensity, as pumped storage is. The SHA-256 of `src/cfo/factors.py` in `prereg_hashes.txt` is that of the frozen file; the changed file's hash is recorded with each run.

## Deviation 2, Mon Nov 16, 2026: one EIA-930 label added to `src/cfo/factors.py`

What changed: the EIA-930 balance files from July to December 2024 onward carry the header "Net Generation (MW) from Solar witho Integrated Battery Storage", a truncated form of "without", which the frozen pattern did not match, so the build stopped as section 3.2 requires. The label now maps to `solar`, as both "Solar with" and "Solar without Integrated Battery Storage" already did. No factor value changed.

Why: the label is solar generation whichever word was cut, and the frozen table maps both full forms to solar.

Effect on the results: none beyond letting the files from July 2024 be read; without it every United States hour from July 2024 would be missing.

## Deviation 3, Thu Nov 19, 2026: the codebook revision of section 3.1 for scope and for end

What changed: `docs/event_codebook.md` is version 2 (sections 3, 5 and 7, and a new section 9) and `docs/coding_prompt.md` is version 2 (rules 3 and 7, and a Recode instruction). `src/cfo/script_code.py` gained `gcp_ir_end` and `code_v2`: for Google Cloud the script now reads the end from the incident report's own "Incident End" line instead of the dashboard header's "ended at" time, and sets none where that line is absent, unreadable, or before the header's begin time. Nothing else in the script changed. Scope, `end_utc` and `end_basis` of every report were recoded in 27 fresh sessions (`logs/coding/v2/manifest.json`).

Why: this is the revision section 3.1 itself provides. The author's blind check agreed with the coded rows on 23 of 30 scopes (76.7 percent) and 20 of 30 ends (66.7 percent), both under 80 percent. Section 9 of the codebook gives each change and the reports behind it.

Effect on the results: 95 of the 269 recoded rows changed (46 in scope, 34 in end; `dataset/recode_v2_changes.csv`); 34 fields where the script and the model differed take the script's value (`dataset/script_model_diffs_v2.csv`). Report 79 could not be recoded, since its Azure review was gone on Thu Nov 19, 2026, and keeps its version 1 codes. The author's codes stand for his 30 reports. The state counts are in `docs/counts.md`; the count is fixed only after the author's check of the fresh sample of 28 (`dataset/author_sample_2.csv`), whose agreement is reported whatever it shows.

The fresh sample, Thu Nov 19, 2026 (`dataset/author_check_2.csv`): scope 28 of 28, end 27 of 28, so no second revision is needed; the author's end for P3 stands.

A diagnostic, not the registered test: on the author's own 30 reports, the version 2 coding gives his scope for 30 of 30 and his end, within 15 minutes, for 28 of 30. These are the reports the revision was written from, so the figure shows only that version 2 states his reading; the fresh sample is the test.

## Deviation 4, Tue Dec 1, 2026: events merge transitively, whatever the row order

What changed: `build_events` in `src/cfo/events.py` only. It joined a report to the first group it matched and stopped, so two groups that a later report bridges stayed apart, and the grouping depended on the row order (reversing the rows changed it). It now joins every pair of reports that the rule links and takes the connected groups, so one event is every report that a chain of links joins. The rule itself is unchanged: one provider, windows that overlap, and a shared region or both global (codebook section 6, preregistration section 3.1). The codebook and the preregistration are untouched. Two tests fail on the old code and pass on the new: the two real cases below, and the same rows in reverse order.

Why: section 6 of the codebook and section 3.1 of the preregistration define one event by overlap and a shared region, which has one answer whatever the order of the rows. The first-match grouping did not give that answer for two incidents.

Effect on the results, from `dataset/coded.csv` unchanged, before any policy run:

| Count | Before | After |
|---|---|---|
| Events | 259 | 257 |
| Merges | 10 | 9 |
| Event-home instances | 1,800 | 1,778 |
| Events kept | 87 | 86 |
| Instances kept | 253 (Google Cloud 156, Azure 97) | 252 (Google Cloud 155, Azure 97) |

| Rule | Instances excluded, before | After | Events excluded, before | After |
|---|---|---|---|---|
| 1 | 0 | 0 | 65 | 65 |
| 2 | 1,289 | 1,268 | 59 | 58 |
| 3 | 28 | 28 | 16 | 16 |
| 4 | 0 | 0 | 0 | 0 |
| 5 | 218 | 218 | 28 | 28 |
| 6 | 1 | 1 | 1 | 1 |
| 7 | 11 | 11 | 3 | 3 |

Only two groups change. Reports 100, 103 and 104 become one event, which is kept; report 103 stood alone and was kept, and 100 and 104 were a kept event, so the kept count drops by one. Reports 172 to 176 become one event, which leaves at rule 2 before and after. No other event's outcome changes.

## Deviation 5, Tue Dec 1, 2026: two sensitivity runs added before any outcome exists

What changed: two sensitivity runs are added to section 8. Neither replaces a primary result; each is reported beside it.

1. Long events: the primary analysis without the 11 of its 86 events whose window is over 24 hours. The longest is the merged event of reports 100, 103 and 104, about 319 hours across 31 regions (Oct 22 to Nov 5, 2024).
2. Report 79: the primary analysis without its event (E078). Report 79 is among the 86 on its version 1 codes, because its Azure review was gone on the recode day (deviation 3).

Why: a few very long events could carry much of a carbon or exposure total, and one event rests on codes that the version 2 recode could not check. Both are named before any policy has been run, so neither can be steered by a result.

Effect on the results: none on the primary analysis. Two more rows in the results, whatever they show.

## Deviation 6, Thu Dec 3, 2026: a time-zone table, and the readings the simulator takes where sections 4 to 8 leave a choice

Written with the simulator and its tests, before any policy has been run on an outage event.

What changed:

1. `dataset/region_tz.csv` is added: one IANA time zone per region of the region table, read from the metro in its `location_doc` column, which is copied beside it. Section 6's diurnal load runs on "the local hour of the home region", and the region table holds no time zone. No value of the region table changes.
2. The simulator (`src/cfo/sim.py`) reads the model this way where the text leaves a choice:
   a. "The nearest region" of the secondary scenarios (full headroom, or the only replica) is the home's candidate with the smallest added latency.
   b. A destination in the impaired set has its own start from its own event-home instance (`instances_ruled.csv`), else the event start.
   c. Recovery time is the minutes spent recovering into a destination, each failover counted and cut at the outage end. Unavailable minutes are those plus any minutes with no candidate left. SLO breach minutes are the unavailable minutes, as section 7 says.
   d. The oracle forecast ranks candidates by their realized carbon over the rest of the window, which with a flat load is the realized mean intensity.
   e. The "random-policy" stream starts afresh for each scenario run, so the same decisions draw the same numbers in every scenario.
   f. The Hodges-Lehmann interval is the 95 percent percentile interval over the same 10,000 resamples that the comparison draws for its mean.
   g. The restore and scale-up values of section 4 have no effect in the primary scenario, where every destination has a replica and full headroom; their sensitivity runs are run as registered and reported as having no effect.
3. Three sensitivity runs of section 8 are not wired into `src/cfo/run_sim.py` yet: the ASSUMED factors at 11 and 820 gCO2eq/kWh (the carbon tables must be rebuilt from the raw generation files), and the minimum durations of 15 and 60 minutes (rule 3 must be re-applied to every instance). They are added before the primary run, or named in the results as not run. Day-only starts removed equals the primary run, since no kept instance has a drawn start.

Why: each reading is the one the text implies, and writing it down before any outcome exists keeps a result from choosing it.

Effect on the results: none yet; no policy has been run.

## Deviation 7, Thu Dec 3, 2026: the three remaining sensitivity runs wired before any run

Written and committed before any policy has been run on an outage event.

What changed: the three sensitivity runs that deviation 6 named as not wired are now in `src/cfo/run_sim.py`.

1. Minimum duration of 15 and 60 minutes: the seven rules of section 3.1 are applied again to every event-home instance with rule 3 at that duration (`rule` in `src/cfo/eligibility.py` takes the duration, 30 by default). At 30 minutes this gives exactly the 252 kept instances, with the same starts, ends and candidates; a test checks it.
2. The ASSUMED factors at 11 and at 820 gCO2eq/kWh: `src/cfo/ci_variant.py` reads the same three sources again, only for the hours the kept instances read, and builds three tables: the frozen factors ("standard"), every ASSUMED factor at 11, and every ASSUMED factor at 820. Each factor run is compared with the nearest-region policy on its own table, as every run is. The standard table is compared with `dataset/ci_hourly.csv.gz` hour by hour and the result is posted (`ci_variant_check.json`), so a source revision since Mon Nov 16, 2026 is counted, not hidden; the standard table's own run is reported beside the two factor runs.
3. `src/cfo/europe.py` takes the factor set as an argument, the frozen set by default; no value changes.

Why: section 8 registers these runs, and deviation 6 promised them before the primary run.

Effect on the results: five more rows of sensitivity runs (minimum duration 15 and 60 minutes; the standard, 11 and 820 gCO2eq/kWh factor tables), whatever they show. None replaces a primary result. (Corrected Mon Dec 7, 2026: this line read "three more rows"; `results/sensitivity.json` holds five.)

## Deviation 8, Thu Dec 3, 2026: per-instance outcomes posted

What changed: the primary part of `src/cfo/run_sim.py` also writes `primary_instances.csv`, every policy's outcome on every instance in every scenario, so each figure can be checked row by row. It was added after the first primary run of Thu Dec 3, 2026, at commit 39b64b2. No computation changed: the rerun gave a `primary.json` identical byte for byte, and every part was then run again from the committed code.

Effect on the results: none; one more file.

## Deviation 9, Thu Dec 3, 2026: no candidate at the first decision, in the avoidance run only

What happened: the sensitivity run in which policies also avoid regions whose own impairment began before the decision stopped on its first instance with every candidate already impaired, before it wrote any result. In the primary runs this cannot happen, because rule 6 leaves at least two candidates and no policy sees impairment.

What changed: section 4 says that with no candidate left, the service is unavailable until the outage ends and the load stays assigned to its last destination. At the first decision that is the home, so the simulator now keeps the load at the home's zone from the first decision to the end, counts the whole outage as unavailable, and records no first destination and no exposure. The rule applies to every policy alike, so the paired difference on such an instance is zero. An instance whose home lacks hourly carbon over its window is left out of that run and counted. A test covers the case.

Effect on the results: none on the primary results, which were run again and are identical; the avoidance run now completes.

## Deviation 10, Fri Dec 4, 2026: the forecast sensitivity run with NESO's published forecast, run after the other results

Written after every other result was public (commit 6f931fb), and committed with the code before the run that is posted.

What happened: sections 3.2 and 5 register a forecast sensitivity run that uses NESO's own published forecast for Great Britain. Section 8, which lists the sensitivity runs, does not name it, and it was not wired when the parts were run on Thu Dec 3, 2026. A review of the manuscript draft found the gap on Fri Dec 4, 2026.

What changed: the run is added to the sensitivity part of `src/cfo/run_sim.py`. Where the text leaves a choice, it is read this way:

1. The forecast is the `forecast` field of the national endpoint of the NESO Carbon Intensity API (`src/cfo/neso_forecast.py`): the mean of an hour's two half-hours with equal weight, as section 3.2 weights the mix. An hour that lacks one is never filled; an instance that needs it is left out of this run and counted.
2. At each decision, a candidate in the GB zone takes NESO's forecast for the hour in which the decision falls, held over the whole window as persistence is. Every other candidate keeps the persistence forecast. The API's history holds one forecast per half-hour and does not say when it was issued, so no forecast for a later hour of the window is read.
3. NESO's forecast is on NESO's own method: its own emission factors, with imports counted. This study's signal uses the frozen lifecycle factors with imports removed. The run puts NESO's figure in the ranking as published, as an operator reading NESO's service would, and counts the carbon of every policy on this study's signal, as every run does. `neso_forecast_check.json` gives both means over the hours read.
4. Nothing else changes: the primary scenario, the primary values and every policy, each compared with the nearest-region policy on the same instances.

Order, stated as it happened: the reading above was written in the code and its tests first. The run was then executed once from the working tree, before this commit, and the reading did not change afterwards; only two counts were added to its output (how many first choices and how many paths differ from the persistence run). Every part was then run again from this commit, and those results are the ones posted.

Why: the run is registered, so it is run and reported whatever it shows, not left out. It comes after the other results, and the paper says so.

Effect on the results: none on any earlier result. One more row of sensitivity runs, whatever it shows.
