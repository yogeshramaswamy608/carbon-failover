"""The simulator and the analysis on made-up events (step 7 of the data verdict: tested before any real run)."""
from datetime import datetime, timedelta, timezone

import numpy as np
import pytest
from scipy import stats

from cfo import analysis as A
from cfo.eligibility import stream
from cfo.sim import (BUDGET, LOWEST, NEAREST, ORACLE, RANDOM, Cand, Carbon, Instance, Params, Policy,
                     Scenario, carbon_kg, load_mw, neso_covered, recovery_min, shifted, simulate)

UTC = timezone.utc
T0 = datetime(2025, 3, 10, 10, 0, tzinfo=UTC)
P = Params()
PRIMARY = Scenario()


def ci_table(values: dict[str, float | list[float]], start=T0 - timedelta(hours=2), hours=12) -> Carbon:
    """Flat or hour-by-hour intensity per zone, from two hours before T0."""
    t = {}
    for z, v in values.items():
        seq = v if isinstance(v, list) else [v] * hours
        t[z] = {start + timedelta(hours=k): float(x) for k, x in enumerate(seq)}
    return Carbon(t)


def inst(minutes=120, impaired=None, cands=None, tz="UTC"):
    cands = cands or [Cand("a", "ZA", 5.0), Cand("b", "ZB", 10.0), Cand("c", "ZC", 20.0)]
    return Instance("E1", "home", T0, T0 + timedelta(minutes=minutes), cands, impaired or {}, tz, "x")


def zero(h, d, t):
    return 0


def test_first_failover_takes_eight_minutes_in_the_primary_scenario():
    i = inst()
    assert all(recovery_min(i, c, PRIMARY, P) == 8.0 for c in i.candidates)


def test_half_headroom_adds_two_scale_up_rounds_and_no_replica_adds_the_restore():
    i = inst()
    half = Scenario(headroom="half_elsewhere")
    assert recovery_min(i, i.candidates[0], half, P) == 8.0      # the nearest region keeps full headroom
    assert recovery_min(i, i.candidates[1], half, P) == 14.0     # 2 rounds of 3 minutes
    rep = Scenario(replica="nearest_only")
    assert recovery_min(i, i.candidates[2], rep, P) == 5 + 1 + 60


def test_nearest_takes_the_smallest_latency_and_ties_go_to_the_region_code():
    ci = ci_table({"ZA": 300, "ZB": 100, "ZC": 50, "ZD": 300})
    i = inst(cands=[Cand("b", "ZB", 5.0), Cand("a", "ZA", 5.0), Cand("c", "ZC", 20.0)])
    assert simulate(i, NEAREST, PRIMARY, P, ci, zero).first == "a"


def test_persistence_reads_the_last_hour_that_ended_before_the_decision():
    # decision at 10:05; the 09:00 hour is the last that ended. ZB is cleanest at 09:00, ZC from 10:00.
    ci = ci_table({"ZA": 300, "ZB": [300, 90, 400, 400] + [400] * 8, "ZC": [300, 300, 50, 50] + [50] * 8})
    out = simulate(inst(), LOWEST, PRIMARY, P, ci, zero)
    assert out.first == "b"
    ora = simulate(inst(), LOWEST, Scenario(forecast="oracle"), P, ci, zero)
    assert ora.first == "c"


def test_carbon_counts_from_the_first_decision_to_the_end_at_the_assigned_region():
    ci = ci_table({"ZA": [0, 0, 100, 200] + [0] * 8, "ZB": 500, "ZC": 500})
    out = simulate(inst(minutes=90), NEAREST, PRIMARY, P, ci, zero)
    # 10:05 to 11:00 at 100 g/kWh, 11:00 to 11:30 at 200, 1 MW, PUE 1.2: kg = MWh x g/kWh
    assert out.carbon_kg == pytest.approx(1.2 * (100 * 55 / 60 + 200 * 30 / 60))


def test_an_impaired_destination_fails_when_the_recovery_into_it_ends():
    ci = ci_table({"ZA": 100, "ZB": 200, "ZC": 300})
    i = inst(impaired={"a": T0 - timedelta(minutes=10)})
    out = simulate(i, NEAREST, PRIMARY, P, ci, zero)
    assert out.path == ["a", "b"] and out.exposed == 1 and out.failovers == 1
    assert out.recovery_min == 16.0 and out.down_min == 16.0
    # load at a from 10:05 to 10:13, at b from 10:13 (decision 8 + 5) to the end
    assert out.carbon_kg == pytest.approx(1.2 * (100 * 8 / 60 + 200 * (120 - 13) / 60))


def test_a_destination_that_fails_later_fails_at_its_own_start():
    ci = ci_table({"ZA": 100, "ZB": 200, "ZC": 300})
    i = inst(impaired={"a": T0 + timedelta(minutes=30)})
    out = simulate(i, NEAREST, PRIMARY, P, ci, zero)
    assert out.path == ["a", "b"]
    assert out.recovery_min == 16.0 and out.down_min == 16.0     # served from 10:08 to 10:30, down again


def test_no_candidate_left_means_unavailable_to_the_end():
    ci = ci_table({"ZA": 100, "ZB": 200})
    i = inst(minutes=60, cands=[Cand("a", "ZA", 5.0), Cand("b", "ZB", 9.0)],
             impaired={"a": T0, "b": T0})
    out = simulate(i, NEAREST, PRIMARY, P, ci, zero)
    assert out.path == ["a", "b"]
    assert out.down_min == 60.0          # 8 + 8 recovering, then stranded from minute 16 to 60
    assert out.recovery_min == 16.0


def test_a_recovery_running_at_the_outage_end_stops():
    ci = ci_table({"ZA": 100, "ZB": 200, "ZC": 300})
    out = simulate(inst(minutes=7), NEAREST, PRIMARY, P, ci, zero)
    assert out.recovery_min == 7.0 and out.down_min == 7.0
    assert out.carbon_kg == pytest.approx(1.2 * 100 * 2 / 60)


def test_budget_bounds_against_the_nearest_choice():
    ci = ci_table({"ZA": 400, "ZB": 100, "ZC": 50})
    i = inst()
    assert simulate(i, BUDGET, PRIMARY, P, ci, zero).first == "c"
    cof = lambda h, d, t: {"a": 0, "b": 0, "c": 3}[d]
    assert simulate(i, BUDGET, PRIMARY, P, ci, cof).first == "b"            # m = 0 rules out c
    assert simulate(i, Policy("budget", m=3), PRIMARY, P, ci, cof).first == "c"
    assert simulate(i, Policy("budget", m=None), PRIMARY, P, ci, cof).first == "c"
    half = Scenario(headroom="half_elsewhere")
    assert simulate(i, BUDGET, half, P, ci, zero).first == "a"              # beta 1 and kappa 0 keep the nearest
    assert simulate(i, Policy("budget", beta=2.0, kappa=1.0), half, P, ci, zero).first == "c"
    assert simulate(i, Policy("budget", beta=2.0, kappa=0.5), half, P, ci, zero).first == "a"  # 1.5 x 0.5 < 1


def test_the_oracle_avoids_the_impaired_set_and_falls_back_to_nearest():
    ci = ci_table({"ZA": 400, "ZB": 100, "ZC": 50})
    assert simulate(inst(impaired={"c": T0}), ORACLE, PRIMARY, P, ci, zero).first == "b"
    all_imp = {"a": T0, "b": T0, "c": T0}
    assert simulate(inst(impaired=all_imp), ORACLE, PRIMARY, P, ci, zero).first == "a"


def test_random_draws_over_healthy_candidates_sorted_by_region_code():
    ci = ci_table({"ZA": 1, "ZB": 1, "ZC": 1})
    i = inst(cands=[Cand("c", "ZC", 1.0), Cand("a", "ZA", 2.0), Cand("b", "ZB", 3.0)])
    want = ["a", "b", "c"][int(stream("random-policy").integers(0, 3))]
    assert simulate(i, RANDOM, PRIMARY, P, ci, zero, stream("random-policy")).first == want


def test_the_window_is_the_same_for_every_policy():
    ci = ci_table({"ZA": 100, "ZB": 100, "ZC": 100})
    outs = [simulate(inst(), pol, PRIMARY, P, ci, zero, stream("random-policy"))
            for pol in (NEAREST, LOWEST, BUDGET, RANDOM, ORACLE)]
    assert len({round(o.carbon_kg, 9) for o in outs}) == 1


def test_diurnal_load_peaks_at_2pm_local():
    d = Scenario(load="diurnal")
    assert load_mw(d, "America/Chicago", datetime(2025, 1, 15, 20, tzinfo=UTC)) == pytest.approx(1.3)
    assert load_mw(d, "UTC", datetime(2025, 1, 15, 2, tzinfo=UTC)) == pytest.approx(0.7)
    assert load_mw(PRIMARY, "UTC", T0) == 1.0


def test_carbon_integrates_over_parts_of_hours():
    ci = ci_table({"ZA": [0, 0, 60, 120] + [0] * 8})
    i = inst()
    kg = carbon_kg(i, "ZA", T0 + timedelta(minutes=30), T0 + timedelta(minutes=90), PRIMARY, P, ci)
    assert kg == pytest.approx(1.2 * (60 * 0.5 + 120 * 0.5))


def test_shifting_moves_the_impaired_starts_too():
    i = inst(impaired={"a": T0 + timedelta(minutes=5)})
    s = shifted(i, timedelta(hours=3))
    assert s.start == T0 + timedelta(hours=3) and s.impaired["a"] == T0 + timedelta(hours=3, minutes=5)


# the analysis

def test_event_means_and_the_budget_rule():
    rows = [{"event_id": "E1", "home": h, "saved_share": v, "saved_kg": 1.0, "exposure_diff": x,
             "recovery_cost_min": c, "down_min": 8.0, "second_failover": s}
            for h, v, x, c, s in [("a", 0.2, 1, 0.0, 0), ("b", 0.4, 0, 0.0, 0)]]
    rows.append({"event_id": "E2", "home": "a", "saved_share": -0.1, "saved_kg": -1.0, "exposure_diff": 0,
                 "recovery_cost_min": 8.0, "down_min": 16.0, "second_failover": 1})
    ev = A.by_event(rows)
    assert ev["E1"]["saved_share"] == pytest.approx(0.3) and ev["E1"]["exposure_diff"] == 0.5
    assert ev["E1"]["within_budget"] == 1 and ev["E2"]["within_budget"] == 0


def test_hodges_lehmann_and_rank_biserial():
    x = np.array([1.0, 2.0, 3.0, -1.0])
    walsh = [(x[i] + x[j]) / 2 for i in range(4) for j in range(i, 4)]
    assert A.hodges_lehmann(x) == pytest.approx(np.median(walsh))
    r = stats.rankdata(np.abs(x))
    assert A.rank_biserial(x) == pytest.approx((r[x > 0].sum() - r[x < 0].sum()) / r.sum())
    assert A.rank_biserial(np.zeros(3)) == 0.0


def test_holm_steps_down():
    h = A.holm([0.01, 0.04, 0.03, 0.005])
    assert [x["reject"] for x in h] == [True, False, False, True]
    assert h[3]["p_holm"] == pytest.approx(0.02) and h[0]["p_holm"] == pytest.approx(0.03)
    assert h[2]["p_holm"] == pytest.approx(0.06) and h[1]["p_holm"] == pytest.approx(0.06)


def test_primary_runs_the_registered_tests_and_draws_in_order():
    rng = np.random.default_rng(1)
    ids = [f"E{k:02d}" for k in range(40)]
    lc = {e: {"saved_share": float(v), "exposure_diff": float(x)} for e, v, x in
          zip(ids, rng.normal(0.1, 0.05, 40), rng.choice([-1, 0, 1], 40))}
    bb = {e: {"saved_share": 0.0, "exposure_diff": 0.0} for e in ids}
    out = A.primary(lc, bb, stream("bootstrap"))
    assert out["tests"] and [c["policy"] + c["outcome"] for c in out["comparisons"]] == [
        "lowest_carboncarbon", "lowest_carbonexposure", "budgetcarbon", "budgetexposure"]
    c0 = out["comparisons"][0]
    x = np.array([lc[e]["saved_share"] for e in ids])
    assert c0["p"] == pytest.approx(stats.wilcoxon(x, zero_method="wilcox", method="auto").pvalue)
    idx = stream("bootstrap").integers(0, 40, size=(10_000, 40))
    assert c0["mean_ci"][0] == pytest.approx(np.percentile(x[idx].mean(axis=1), 2.5))
    assert out["comparisons"][2]["note"].startswith("no nonzero difference")
    few = A.primary({e: lc[e] for e in ids[:10]}, {e: bb[e] for e in ids[:10]}, stream("bootstrap"))
    assert not few["tests"] and few["comparisons"][0]["p"] is None


def test_the_error_budget_is_21_9_minutes():
    assert A.ERROR_BUDGET_MIN == pytest.approx(0.0005 * 43_829.1)   # section 7: 21.9 minutes
    assert round(A.ERROR_BUDGET_MIN, 1) == 21.9


def test_the_real_data_loads_the_fixed_count_without_running_a_policy():
    """docs/counts.md: 86 events and 252 instances. Loading builds candidate sets only; no outcome."""
    from cfo.run_sim import Data
    d = Data()
    insts, skipped = d.instances(P)
    assert len(insts) == 252 and len({i.event_id for i in insts}) == 86 and skipped == {}
    assert all(len(i.candidates) >= 2 for i in insts)
    ruled = {(r["event_id"], r["home"]): r["candidates"] for r in d.kept}
    assert all(";".join(c.region for c in i.candidates) == ruled[(i.event_id, i.home)] for i in insts)


def _fake_dataset(root, z3="Z3"):
    """Three regions of one provider, two made-up events, flat carbon per zone over two days."""
    import csv
    import gzip
    import os
    os.makedirs(root, exist_ok=True)
    regions = [("r1", 40.0, -75.0, "Z1"), ("r2", 40.5, -75.5, "Z2"), ("r3", 41.0, -76.0, z3)]
    with open(os.path.join(root, "region_table.csv"), "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["provider", "region", "geo", "lat", "lon", "zone", "ga_date", "ga_precision", "included"])
        for r, la, lo, z in regions:
            w.writerow(["x", r, "US", la, lo, z, "2020", "year", "yes"])
    with open(os.path.join(root, "region_tz.csv"), "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["provider", "region", "location_doc", "tz"])
        for r, *_ in regions:
            w.writerow(["x", r, "made up", "America/New_York"])
    with open(os.path.join(root, "events.csv"), "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["event_id", "provider", "corpus_nos", "scope", "regions", "start_utc", "services_n", "published_utc"])
        w.writerow(["E1", "x", "2", "regional", "r1", "2025-03-10T10:00Z", "1", "2025-03-11"])
        w.writerow(["E2", "x", "1", "multi_region", "r1;r2", "2025-03-10T12:30Z", "3", "2025-03-12"])
        w.writerow(["E0", "x", "P1", "regional", "r1;r3", "2024-01-01T00:00Z", "1", "2024-01-02"])
        w.writerow(["E3", "x", "3", "regional", "r1", "2025-03-10T15:00Z", "1", "2025-03-12"])
    with open(os.path.join(root, "instances_ruled.csv"), "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["event_id", "provider", "home", "impaired", "start_utc", "end_utc", "start_precision", "duration_min",
                    "start", "end", "scope", "outcome", "candidates"])
        w.writerow(["E1", "x", "r1", "", "2025-03-10T10:00Z", "2025-03-10T12:00Z", "minute", "", "2025-03-10T10:00Z",
                    "2025-03-10T12:00Z", "regional", "kept", "r2;r3"])
        w.writerow(["E2", "x", "r1", "r2", "2025-03-10T12:30Z", "2025-03-10T14:00Z", "minute", "", "2025-03-10T12:30Z",
                    "2025-03-10T14:00Z", "multi_region", "kept", "r2;r3"])
        w.writerow(["E2", "x", "r2", "r1", "2025-03-10T12:40Z", "2025-03-10T14:00Z", "minute", "", "2025-03-10T12:40Z",
                    "2025-03-10T14:00Z", "multi_region", "kept", "r1;r3"])
        w.writerow(["E3", "x", "r1", "", "2025-03-10T15:00Z", "2025-03-10T15:20Z", "minute", "", "", "",
                    "regional", "3", ""])
    with gzip.open(os.path.join(root, "ci_hourly.csv.gz"), "wt", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["zone", "utc_start", "ci_g_per_kwh"])
        for z, v in (("Z1", 300), ("Z2", 200), (z3, 100)):
            for k in range(48):
                h = datetime(2025, 3, 10, tzinfo=UTC) + timedelta(hours=k)
                w.writerow([z, h.strftime("%Y-%m-%dT%H:%MZ"), v])


def test_every_part_of_the_runner_works_end_to_end_on_made_up_files(tmp_path, monkeypatch):
    import importlib
    import json
    data = tmp_path / "data"
    _fake_dataset(str(data))
    monkeypatch.setenv("CFO_DATA", str(data))
    import cfo.run_sim as R
    R = importlib.reload(R)
    out = tmp_path / "out"
    for part in ("primary", "grid", "sensitivity", "hours"):
        assert R.main([str(out), "--part", part]) == 0
        assert (out / f"{part}.json").exists() and (out / f"run_record_{part}.json").exists()
    prim = json.load(open(out / "primary.json"))
    s = prim["scenarios"]["primary"]
    assert s["events"] == 2 and s["instances"] == 3
    assert prim["scenarios"]["primary"]["primary_tests"]["tests"] is False      # under 30 events
    lc = s["policies"]["lowest_carbon"]
    # E1: nearest r2 at 200 against r3 at 100 saves half; E2 from r1: r3 (100) against r2 (200, impaired);
    # E2 from r2: nearest r1 (300, impaired) against r3 (100)
    assert lc["mean_saved_share"] > 0 and lc["mean_exposure_diff"] < 0
    rec = json.load(open(out / "run_record_primary.json"))
    assert set(rec["inputs"]) == set(R.INPUTS) and rec["master_seed"] == "20261115:carbon-failover"
    sens = json.load(open(out / "sensitivity.json"))["runs"]
    assert sens["minimum_duration=15"]["instances"] == 4 and sens["minimum_duration=60"]["instances"] == 3
    assert "not_run" in sens["factors_assumed_11"] and "not_run" in sens["neso_forecast"]
    hours = json.load(open(out / "hours.json"))["events"]
    assert set(hours) == {"E1", "E2"} and hours["E1"]["hours_run"] > 0
    monkeypatch.delenv("CFO_DATA")
    importlib.reload(R)


def test_rules_again_at_30_minutes_give_the_fixed_set_and_the_other_durations_nest():
    """Section 8's minimum-duration runs: at the primary 30 minutes the re-ruled set equals the kept set."""
    from cfo.run_sim import Data
    d = Data()
    key = lambda rows: {(r["event_id"], r["home"]): (r["start"], r["end"], r["candidates"]) for r in rows}
    k30, k15, k60 = key(d.rerule(30)), key(d.rerule(15)), key(d.rerule(60))
    assert k30 == key(d.kept)
    assert set(k60) <= set(k30) <= set(k15)


def test_eia_rows_of_the_variant_builder_match_eia_rows_and_swap_only_assumed_factors(tmp_path):
    from cfo import ci_variant as V
    from cfo.eia import rows
    from cfo.factors import FACTORS
    f = tmp_path / "b.csv"
    f.write_text("Balancing Authority,UTC Time at End of Hour,Net Generation (MW) from Coal,"
                 "Net Generation (MW) from Natural Gas,Net Generation (MW) from Unknown Fuel Sources,"
                 "Net Generation (MW) from Battery Storage\n"
                 "PJM,03/10/2025 11:00:00 AM,100,\"1,000\",50,30\n"
                 "XXX,03/10/2025 11:00:00 AM,100,100,100,0\n", encoding="utf-8")
    want = {"PJM": {"2025-03-10T10:00Z"}}
    out = V.eia_rows(str(f), want)
    std = {(b, h): ci for b, h, ci, _ in rows(str(f)) if b == "PJM"}
    assert out["standard"] == pytest.approx(std)
    gen = 100 + 1000 + 50
    base = 100 * FACTORS["coal"] + 1000 * FACTORS["natural_gas"]
    assert out["assumed_11"][("PJM", "2025-03-10T10:00Z")] == pytest.approx((base + 50 * 11) / gen)
    assert out["assumed_820"][("PJM", "2025-03-10T10:00Z")] == pytest.approx((base + 50 * 820) / gen)
    assert ("XXX", "2025-03-10T10:00Z") not in out["standard"]


def test_the_switching_zone_and_month_bounds():
    from cfo import ci_variant as V
    assert V.sources("WACM>BHBA@2026-04-01T00:00Z") == [("WACM", "", "2026-04-01T00:00Z"), ("BHBA", "2026-04-01T00:00Z", "9999")]
    assert V.month_bounds("2024-12") == ("2024-12-01T00:00Z", "2025-01-01T00:00Z")
    rows = V.to_table_zones({("WACM", "2026-03-31T23:00Z"): 500.0, ("BHBA", "2026-04-01T00:00Z"): 400.04,
                             ("BHBA", "2026-03-31T23:00Z"): 1.0}, {"WACM>BHBA@2026-04-01T00:00Z"})
    assert rows == {("WACM>BHBA@2026-04-01T00:00Z", "2026-03-31T23:00Z"): "500.0",
                    ("WACM>BHBA@2026-04-01T00:00Z", "2026-04-01T00:00Z"): "400.0"}


def test_energy_charts_and_neso_take_a_factor_set_and_default_to_the_frozen_one():
    from cfo import europe
    from cfo.ci_variant import SETS
    d = {"unix_seconds": [1741600800, 1741601700],
         "production_types": [{"name": "Fossil gas", "data": [100, 100]}, {"name": "Others", "data": [100, 300]}]}
    assert europe.ec_hours(d) == europe.ec_hours(d, SETS["standard"])
    ci11, _ = europe.ec_hours(d, SETS["assumed_11"])["2025-03-10T10:00Z"]
    assert ci11 == pytest.approx((200 * SETS["standard"]["natural_gas"] + 400 * 11) / 600)
    mix = [{"fuel": "gas", "perc": 50}, {"fuel": "other", "perc": 25}, {"fuel": "imports", "perc": 25}]
    assert europe.neso_halfhour_intensity(mix, SETS["assumed_820"]) == pytest.approx(
        (50 * SETS["standard"]["natural_gas"] + 25 * 820) / 75)


def test_with_every_candidate_avoided_at_the_first_decision_the_load_stays_at_home():
    ci = ci_table({"ZA": 100, "ZB": 200, "ZH": 300})
    i = inst(minutes=60, cands=[Cand("a", "ZA", 5.0), Cand("b", "ZB", 9.0)],
             impaired={"a": T0 - timedelta(minutes=1), "b": T0})
    i.home_zone = "ZH"
    out = simulate(i, LOWEST, Scenario(avoid_started=True), P, ci, zero)
    assert out.first == "" and out.exposed == 0 and out.path == [] and out.down_min == 60.0
    assert out.carbon_kg == pytest.approx(1.2 * 300 * 55 / 60)     # at home from 10:05 to 11:00
    assert simulate(i, LOWEST, PRIMARY, P, ci, zero).first == "a"   # without the avoidance, a is chosen


NESO = Scenario(forecast="neso")


def test_the_neso_forecast_replaces_persistence_for_a_candidate_in_great_britain_only():
    # decision at 10:05. Persistence reads 09:00: GB at 90 is cleanest. NESO's forecast for the 10:00 hour is 250.
    cands = [Cand("a", "ZA", 5.0), Cand("b", "GB", 10.0), Cand("c", "ZC", 20.0)]
    ci = ci_table({"ZA": 300, "GB": 90, "ZC": 200})
    assert simulate(inst(cands=cands), LOWEST, PRIMARY, P, ci, zero).first == "b"
    ci.neso = {T0 + timedelta(hours=k): 250.0 for k in range(3)}
    out = simulate(inst(cands=cands), LOWEST, NESO, P, ci, zero)
    assert out.first == "c"                                    # 250 for GB against 200 for ZC
    # carbon is counted on the study's signal at the chosen region, never on the forecast
    assert out.carbon_kg == pytest.approx(1.2 * 200 * 115 / 60)
    ci.neso = {T0 + timedelta(hours=k): 50.0 for k in range(3)}
    assert simulate(inst(cands=cands), LOWEST, NESO, P, ci, zero).first == "b"
    assert simulate(inst(cands=cands), NEAREST, NESO, P, ci, zero).first == "a"   # nearest reads no forecast


def test_the_neso_run_leaves_an_instance_without_a_british_candidate_as_it_was():
    ci = ci_table({"ZA": 300, "ZB": [300, 90, 400, 400] + [400] * 8, "ZC": [300, 300, 50, 50] + [50] * 8})
    for pol in (LOWEST, BUDGET, NEAREST, ORACLE):
        a, b = simulate(inst(), pol, PRIMARY, P, ci, zero), simulate(inst(), pol, NESO, P, ci, zero)
        assert (a.first, a.path, a.carbon_kg) == (b.first, b.path, b.carbon_kg)
    assert neso_covered(inst(), P, ci)                         # no forecast is read, so none can be missing


def test_the_neso_run_needs_a_forecast_for_every_hour_it_may_decide_in():
    cands = [Cand("a", "ZA", 5.0), Cand("b", "GB", 10.0)]
    ci = ci_table({"ZA": 300, "GB": 90})
    i = inst(minutes=120, cands=cands)                         # may decide in the 10:00 and 11:00 hours
    ci.neso = {T0: 100.0}
    assert not neso_covered(i, P, ci)
    ci.neso[T0 + timedelta(hours=1)] = 100.0
    assert neso_covered(i, P, ci)
    # a second decision reads the forecast of its own hour: a fails at 10:08, the next decision is at 11:05
    j = inst(minutes=120, cands=[Cand("a", "ZA", 5.0), Cand("b", "GB", 10.0), Cand("c", "ZC", 20.0)],
             impaired={"a": T0 + timedelta(minutes=60)})
    ci2 = ci_table({"ZA": 50, "GB": 90, "ZC": 200})
    ci2.neso = {T0: 100.0, T0 + timedelta(hours=1): 400.0}
    assert simulate(j, LOWEST, NESO, P, ci2, zero).path == ["a", "c"]
    ci2.neso[T0 + timedelta(hours=1)] = 100.0
    assert simulate(j, LOWEST, NESO, P, ci2, zero).path == ["a", "b"]


def test_the_neso_hourly_forecast_is_the_mean_of_two_half_hours_and_a_short_hour_is_dropped():
    from cfo import neso_forecast as N
    recs = [{"from": "2025-03-10T09:30Z", "intensity": {"forecast": 999, "actual": 1}},
            {"from": "2025-03-10T10:00Z", "intensity": {"forecast": 100, "actual": 90}},
            {"from": "2025-03-10T10:30Z", "intensity": {"forecast": 200, "actual": None}},
            {"from": "2025-03-10T11:00Z", "intensity": {"forecast": None, "actual": 80}},
            {"from": "2025-03-10T11:30Z", "intensity": {"forecast": 120, "actual": 80}}]
    assert N.hourly(recs) == {"2025-03-10T10:00Z": (150.0, None)}
    h = [T0, T0 + timedelta(hours=1), T0 + timedelta(hours=5)]
    assert N.spans(set(h)) == [(T0, T0 + timedelta(hours=2)), (T0 + timedelta(hours=5), T0 + timedelta(hours=6))]
    long = {T0 + timedelta(hours=k) for k in range(14 * 24)}
    assert all(b - a <= N.MAX_SPAN for a, b in N.spans(long)) and len(N.spans(long)) == 2
    i = inst(minutes=125)
    assert N.decision_hours(i, P) == [T0, T0 + timedelta(hours=1), T0 + timedelta(hours=2)]


def test_the_sensitivity_part_runs_the_neso_forecast_when_its_file_is_there(tmp_path, monkeypatch):
    import csv
    import gzip
    import importlib
    import json
    data = tmp_path / "data"
    _fake_dataset(str(data), z3="GB")
    monkeypatch.setenv("CFO_DATA", str(data))
    import cfo.run_sim as R
    R = importlib.reload(R)
    out = tmp_path / "out"
    out.mkdir()
    with gzip.open(out / "neso_forecast.csv.gz", "wt", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["zone", "utc_start", "forecast_g_per_kwh", "neso_actual_g_per_kwh"])
        for k in range(10, 14):                                 # 14:00 is not needed: both events end by 14:00
            w.writerow(["GB", f"2025-03-10T{k:02d}:00Z", "400.0", ""])
    assert R.main([str(out), "--part", "sensitivity"]) == 0
    run = json.load(open(out / "sensitivity.json"))["runs"]["neso_forecast"]
    # all three instances have r3 (GB) as a candidate; at 400 it is no longer the cleanest forecast
    assert run["instances"] == 3 and run["instances_with_a_gb_candidate"] == 3 and run["skipped"] == {}
    assert run["first_choice_differs_from_persistence"]["lowest_carbon"] == 3
    assert run["path_differs_from_persistence"]["lowest_carbon"] == 3
    # E1 from r1: both policies now take r2, so nothing is saved; persistence took r3 and saved half
    assert run["policies"]["lowest_carbon"]["mean_saved_share"] < 0.2
    monkeypatch.delenv("CFO_DATA")
    importlib.reload(R)
