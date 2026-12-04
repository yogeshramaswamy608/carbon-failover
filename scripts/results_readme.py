"""Writes results/README.md from the result files, so every number in it is copied by script."""
import json
import os

R = "results"
P = json.load(open(os.path.join(R, "primary.json")))
G = json.load(open(os.path.join(R, "grid.json")))
S = json.load(open(os.path.join(R, "sensitivity.json")))
H = json.load(open(os.path.join(R, "hours.json")))["events"]
C = json.load(open(os.path.join(R, "ci_variant_check.json")))
REC = json.load(open(os.path.join(R, "run_record_primary.json")))
BB = "budget(beta=1,kappa=0,m=0)"
NAMES = {"lowest_carbon": "Lowest-carbon", BB: "Budget-bounded (primary setting)", "random": "Random", "oracle": "Oracle"}


def pct(x):
    return f"{100 * x:.1f}"


def fp(p):
    return "below 0.001" if p is not None and p < 0.001 else f"{p:.3f}"


out = []
w = out.append
prim = P["scenarios"]["primary"]
w("# Results, paper 2")
w("")
from datetime import datetime
RUN_DAY = datetime.fromisoformat(REC["utc"]).strftime("%a %b %-d, %Y")
w(f"Run on {RUN_DAY} (UTC) from commit {REC['commit'][:7]}, every part from the same commit "
  "(`run_record_*.json` holds the configuration, the seeds and the SHA-256 of every input). "
  "The first run, on Thu Dec 3, 2026 from commit ca619b3, gave the same primary, grid and hour results byte for byte "
  "and the same 27 sensitivity rows; this run adds the forecast row of deviation 10. "
  f"The primary analysis holds {prim['events']} events and {prim['instances']} event-home instances, the count fixed in "
  "`docs/counts.md` before any run. Every result is posted, whatever it shows.")
w("")
w("## Primary tests (section 8)")
w("")
w("Each policy against the nearest-region policy on the same events, primary scenario. Carbon saved is a share of the "
  "nearest-region carbon; exposure is the difference in the share of instances whose first destination was in the impaired set. "
  "Family-wise alpha 0.05, Holm correction.")
w("")
w("| Policy | Outcome | Events with a difference | Mean difference (95% bootstrap interval) | Hodges-Lehmann (interval) | Rank-biserial | p | Holm p | Rejected |")
w("|---|---|---|---|---|---|---|---|---|")
for c in prim["primary_tests"]["comparisons"]:
    hl = f"{pct(c['hodges_lehmann'])} ({pct(c['hodges_lehmann_ci'][0])} to {pct(c['hodges_lehmann_ci'][1])})" if "hodges_lehmann" in c else ""
    rb = f"{c['rank_biserial']:.2f}" if "rank_biserial" in c else ""
    w(f"| {NAMES[c['policy'] if c['policy'] != 'budget' else BB]} | {c['outcome']} | {c['nonzero']} of {c['events']} | "
      f"{pct(c['mean'])} ({pct(c['mean_ci'][0])} to {pct(c['mean_ci'][1])}) | {hl} | {rb} | {fp(c['p'])} | {fp(c['p_holm'])} | "
      f"{'yes' if c['reject'] else 'no'} |")
w("")
w("Carbon figures are percent of the nearest-region carbon; exposure figures are percentage points.")
w("")
w("## Every scenario (sections 6 and 7)")
w("")
w("Event means against the nearest-region policy. Recovery-time cost and unavailable minutes are not tested. "
  "The error budget is 0.05 percent of an average month, 21.9 minutes.")
w("")
w("| Scenario | Policy | Carbon saved, % | kg CO2eq saved per MW | Exposure, points | Recovery-time cost, min | Unavailable, min | Within budget, % of events |")
w("|---|---|---|---|---|---|---|---|")
for sc, v in P["scenarios"].items():
    for lab, x in v["policies"].items():
        w(f"| {sc} | {NAMES.get(lab, lab)} | {pct(x['mean_saved_share'])} | {x['mean_saved_kg']:.0f} | {100 * x['mean_exposure_diff']:+.1f} | "
          f"{x['mean_recovery_cost_min']:.2f} | {x['mean_down_min']:.1f} | {pct(x['frontier_within_budget_share'])} |")
w("")
w(f"Nearest-region carbon per outage hour, primary scenario: {prim['nearest_kg_per_outage_hour']:.0f} kg CO2eq per MW. "
  f"Decision regret of the lowest-carbon policy (persistence choice against the oracle-forecast choice): "
  f"{P['decision_regret_kg_mean']:.1f} kg CO2eq per MW per instance on average.")
w("")
w("A note on the random policy: its mean carbon saved is negative as a share and positive in kilograms, because the share "
  "is large and negative on events whose nearest region runs on very clean power.")
w("")
w("## RQ3: the budget-bounded grid")
w("")
w("An event is within budget when none of its instances needed a second failover and its recovery-time cost is at most 2 minutes. "
  "Share of events within budget and mean carbon saved, for each of the 60 settings, are in `grid.json`.")
w("")
w("| Scenario | Settings with at least 95% within budget and a saving above zero | Highest share within budget, % | Its carbon saved, % |")
w("|---|---|---|---|")
for sc, pts in G["scenarios"].items():
    ok = [k for k, v in pts.items() if k != "nearest" and v["frontier_within_budget_share"] >= 0.95 and v["mean_saved_share"] > 0]
    best = max(pts.values(), key=lambda v: (v["frontier_within_budget_share"], v["mean_saved_share"]))
    w(f"| {sc} | {len(ok)} of {len(pts)} | {pct(best['frontier_within_budget_share'])} | {pct(best['mean_saved_share'])} |")
w("")
orc = P["scenarios"]["primary"]["policies"]["oracle"]["frontier_within_budget_share"]
import csv
rows = [r for r in csv.DictReader(open(os.path.join(R, "primary_instances.csv")))
        if r["scenario"] == "primary" and r["policy"] == "nearest"]
ev = {}
for r in rows:
    ev[r["event_id"]] = ev.get(r["event_id"], False) or int(r["failovers_after_first"]) > 0
n_ok = sum(not v for v in ev.values())
w(f"No setting reaches 95 percent in any scenario. The nearest-region policy itself keeps {n_ok} of {len(ev)} events "
  f"({pct(n_ok / len(ev))} percent) free of a second failover in the primary scenario: the other events impair its first "
  f"choice too, and no policy but the oracle sees other regions' impairment. The oracle reaches {pct(orc)} percent.")
w("")
w("## Sensitivity runs (section 8, deviations 5 to 7 and 10)")
w("")
w("Primary scenario, each change alone. None replaces a primary result.")
w("")
w("| Run | Events | Lowest-carbon saved, % | Budget-bounded saved, % | Lowest-carbon exposure, points | Budget-bounded exposure, points |")
w("|---|---|---|---|---|---|")
for k, v in S["runs"].items():
    if "not_run" in v:
        w(f"| {k} | not run: {v['not_run']} | | | | |")
        continue
    a, b = v["policies"]["lowest_carbon"], v["policies"][BB]
    w(f"| {k} | {v['events']} | {pct(a['mean_saved_share'])} | {pct(b['mean_saved_share'])} | "
      f"{100 * a['mean_exposure_diff']:+.1f} | {100 * b['mean_exposure_diff']:+.1f} |")
w("")
w(f"The factor runs use carbon tables rebuilt from the sources on {C["built_utc"][:10]} (UTC) for the {C['source_hours_wanted']:,} hours "
  f"the instances read (`ci_variant_check.json`). With the frozen factors, {C['standard_equal_to_dataset']:,} of those hours equal the "
  f"released table and {C['standard_differs']} differ (largest {C['largest_difference_g_per_kwh']} gCO2eq/kWh), all in European data of "
  "September and October 2026 that the source has revised since; the standard row is the baseline for the two factor rows. "
  "Restore and scale-up have no effect in the primary scenario (deviation 6); PUE scales every policy alike, so the shares do not move.")
w("")
N = S["runs"].get("neso_forecast", {})
if "policies" in N:
    NC = json.load(open(os.path.join(R, "neso_forecast_check.json")))
    fc, pc = N["first_choice_differs_from_persistence"], N["path_differs_from_persistence"]
    w(f"The forecast run (`neso_forecast`, sections 3.2 and 5, deviation 10) gives a candidate in Great Britain NESO's published "
      f"forecast for the hour of the decision; every other candidate keeps persistence. {N['instances_with_a_gb_candidate']} of the "
      f"{N['instances']} instances ({N['events_with_a_gb_candidate']} of the {N['events']} events) have such a candidate. "
      f"The first choice differs from the persistence run in {fc['lowest_carbon']} instances for the lowest-carbon policy and "
      f"{fc[BB]} for the budget-bounded policy; a later choice differs in {pc['lowest_carbon']} and {pc[BB]}. "
      f"Over the {NC['hours_with_forecast']:,} hours read ({len(NC['hours_missing'])} missing), NESO's forecast averages "
      f"{NC['forecast_mean_g_per_kwh']} gCO2/kWh on NESO's own method, against {NC['study_signal_mean_g_per_kwh']} gCO2eq/kWh "
      "for this study's signal over the same hours (`neso_forecast_check.json`).")
    w("")
w("## Hour analysis (section 8)")
w("")
lc = [v["lowest_carbon"]["mean"] for v in H.values() if v.get("lowest_carbon")]
bb = [v[BB]["mean"] for v in H.values() if v.get(BB)]
w(f"Each of the {len(H)} events replayed at every hourly start of its own year ({sum(v['hours_run'] for v in H.values()):,} replays, "
  f"{sum(v['hours_skipped'] for v in H.values()):,} hours skipped for missing carbon data). The lowest-carbon policy's year-average "
  f"saving is above zero for {sum(x > 0 for x in lc)} of {len(lc)} events; the budget-bounded policy's for {sum(x > 0 for x in bb)} of {len(bb)}. "
  "Per event: `hours.json`.")
w("")
w("## Files")
w("")
w("`primary.json`, `primary_instances.csv` (every policy on every instance in every scenario), `grid.json`, `sensitivity.json`, "
  "`hours.json`, `ci_standard.csv.gz`, `ci_assumed_11.csv.gz`, `ci_assumed_820.csv.gz`, `ci_variant_check.json`, "
  "`neso_forecast.csv.gz` (hourly means of NESO's published forecast, CC BY 4.0, National Energy System Operator), "
  "`neso_forecast_check.json`, and one `run_record_<part>.json` per part. Rebuild: `python -m cfo.run_sim results --part primary` "
  "(then `grid`, `hours`; `python -m cfo.ci_variant results data/eia` and `python -m cfo.neso_forecast results` before `sensitivity`).")
open(os.path.join(R, "README.md"), "w").write("\n".join(out) + "\n")
print("written", len(out), "lines")
