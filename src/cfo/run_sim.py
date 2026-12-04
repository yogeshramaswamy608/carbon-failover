"""Runs the policies of section 5 on the kept event-home instances and writes the results of sections 7 and 8.

Usage: python -m cfo.run_sim OUT_DIR [--part primary|grid|sensitivity|hours]

Reads dataset/instances_ruled.csv, events.csv, region_table.csv, region_tz.csv and ci_hourly.csv.gz.
Writes OUT_DIR/<part>.json and OUT_DIR/run_record.json (configuration, commit, seeds, input SHA-256).
"""
from __future__ import annotations

import csv
import gzip
import hashlib
import json
import os
import subprocess
import sys
from dataclasses import asdict, replace
from datetime import datetime, timedelta, timezone

from . import analysis as A
from .eligibility import MASTER, added_rtt_ms, load_regions, rule, stream
from .events import t as parse_t
from .sim import (BUDGET, LOWEST, NEAREST, NESO_ZONE, ORACLE, RANDOM, Cand, Carbon, Instance, Params, Policy,
                  Scenario, floor_hour, neso_covered, shifted, simulate)

DATA = os.environ.get("CFO_DATA", "dataset")   # a test points it at made-up files
INPUTS = ["instances_ruled.csv", "events.csv", "region_table.csv", "region_tz.csv", "ci_hourly.csv.gz"]
SCENARIOS = [Scenario(),
             Scenario("headroom_half_elsewhere", headroom="half_elsewhere"),
             Scenario("replica_nearest_only", replica="nearest_only"),
             Scenario("diurnal_load", load="diurnal"),
             Scenario("oracle_forecast", forecast="oracle")]
GRID = [Policy("budget", b, k, m) for b in (1.0, 1.25, 1.5, 2.0, 9.0) for k in (0.0, 0.5, 1.0)
        for m in (0, 1, 2, None)]
SENSITIVITY = [("detection", 1.0), ("detection", 15.0), ("steering", 0.5), ("steering", 5.0),
               ("promotion", 1.0), ("promotion", 10.0), ("restore", 30.0), ("restore", 240.0),
               ("scale_round", 1.0), ("scale_round", 10.0), ("pue", 1.1), ("pue", 1.5),
               ("route", 1.2), ("route", 2.0), ("bound_ms", 30.0), ("bound_ms", 80.0)]


def corpus_rank(no: str) -> int:
    """Row order of corpus.csv 1.0.0: numbers 1 to 447, then P1 to P50 (section 10)."""
    return 1000 + int(no[1:]) if no.startswith("P") else int(no)


def sha(path: str) -> str:
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


class Data:
    def __init__(self, root: str = DATA, zones: set[str] | None = None, ci_file: str | None = None):
        self.root = root
        self.regions = load_regions(os.path.join(root, "region_table.csv"))
        self.tz = {r["region"]: r["tz"] for r in csv.DictReader(open(os.path.join(root, "region_tz.csv")))}
        self.events = {e["event_id"]: e for e in csv.DictReader(open(os.path.join(root, "events.csv")))}
        self.rows = list(csv.DictReader(open(os.path.join(root, "instances_ruled.csv"))))
        self.kept = [r for r in self.rows if r["outcome"] == "kept"]
        self.ev_rank = {k: min(corpus_rank(n) for n in e["corpus_nos"].split(";")) for k, e in self.events.items()}
        self.kept.sort(key=lambda r: (self.ev_rank[r["event_id"]], r["home"]))
        self.own_start = {}
        for r in self.rows:
            s = r["start"] or r["start_utc"] or self.events[r["event_id"]]["start_utc"]
            if s:
                self.own_start[(r["event_id"], r["home"])] = parse_t(s)
        need = zones or {r["zone"] for r in self.regions.values()}
        table: dict[str, dict[datetime, float]] = {z: {} for z in need}
        with gzip.open(ci_file or os.path.join(root, "ci_hourly.csv.gz"), "rt", newline="") as fh:
            for r in csv.DictReader(fh):
                if r["zone"] in table:
                    table[r["zone"]][parse_t(r["utc_start"])] = float(r["ci_g_per_kwh"])
        self.ci = Carbon(table)
        self._cof: dict[str, list[tuple[set[str], str]]] = {}
        for e in self.events.values():
            if e["scope"] in ("regional", "multi_region") and e["regions"] and e["published_utc"]:
                self._cof.setdefault(e["provider"], []).append((set(e["regions"].split(";")), e["published_utc"][:10]))

    def cofail_fn(self, provider: str, shift: timedelta = timedelta(0)):
        """Section 5: events of the provider that impaired both h and d, published before the day of t.
        In the hour analysis, t is moved back to the real decision time."""
        evs = self._cof.get(provider, [])

        def f(h: str, d: str, t: datetime) -> int:
            day = (t - shift).date().isoformat()
            return sum(1 for regs, pub in evs if h in regs and d in regs and pub < day)
        return f

    def instance(self, r: dict, p: Params) -> tuple[Instance | None, str]:
        """The instance under parameters p. Route factor and latency bound change the candidate sets;
        an instance left with fewer than two candidates, or without carbon for one, is skipped and counted."""
        home = self.regions[(r["provider"], r["home"])]
        s, e = parse_t(r["start"]), parse_t(r["end"])
        cands = []
        for c in sorted(self.regions.values(), key=lambda c: c["region"]):
            if (c["provider"] == home["provider"] and c["region"] != home["region"] and c["geo"] == home["geo"]
                    and c["ga_end"] is not None and s >= c["ga_end"]):
                lat = added_rtt_ms(home["latlon"], c["latlon"], route=p.route)
                if lat <= p.bound_ms:
                    cands.append(Cand(c["region"], c["zone"], lat))
        if len(cands) < 2:
            return None, "fewer than two candidates"
        h = floor_hour(s) - timedelta(hours=1)
        while h < e:
            if not all(self.ci.has(c.zone, h) for c in cands):
                return None, "carbon missing for a candidate"
            h += timedelta(hours=1)
        imp = {}
        names = {c.region for c in cands}
        for reg in filter(None, r["impaired"].split(";")):
            if reg in names:
                imp[reg] = self.own_start.get((r["event_id"], reg)) or parse_t(self.events[r["event_id"]]["start_utc"])
        return Instance(r["event_id"], r["home"], s, e, cands, imp, self.tz[r["home"]], r["provider"], home["zone"]), ""

    def rerule(self, min_dur: int) -> list[dict]:
        """Section 8's minimum-duration sensitivity: the seven rules of section 3.1 applied again to every
        instance with rule 3 at min_dur minutes, start-hour draws as in cfo.eligibility."""
        hours = {z: {h.strftime("%Y-%m-%dT%H:%MZ") for h in t} for z, t in self.ci.t.items()}
        flagged = sorted((r for r in self.rows if r["start_precision"] == "day" and r["duration_min"]),
                         key=lambda r: (self.ev_rank[r["event_id"]], r["home"]))
        rng = stream("start-hour")
        draws = {(r["event_id"], r["home"]): int(rng.integers(0, 24)) for r in flagged}
        kept = []
        for r in self.rows:
            o, info = rule(r, self.regions, hours, draws, min_dur=min_dur)
            if o == "kept":
                kept.append({**r, **{k: info.get(k, "") for k in ("start", "end", "start_drawn", "candidates")}})
        kept.sort(key=lambda r: (self.ev_rank[r["event_id"]], r["home"]))
        return kept

    def instances(self, p: Params, keep=None, rows: list[dict] | None = None) -> tuple[list[Instance], dict[str, int]]:
        out, skipped = [], {}
        for r in (self.kept if rows is None else rows):
            if keep and not keep(r):
                continue
            i, why = self.instance(r, p)
            if i is None:
                skipped[why] = skipped.get(why, 0) + 1
            else:
                out.append(i)
        return out, skipped


def run(data: Data, insts: list[Instance], policies: list[Policy], scn: Scenario, p: Params) -> dict:
    """Each policy on every instance, in the registered order; random draws come from a fresh stream."""
    res = {}
    for pol in policies:
        rng = stream("random-policy") if pol.name == "random" else None
        res[pol.label] = {(i.event_id, i.home): simulate(i, pol, scn, p, data.ci, data.cofail_fn(i.provider), rng)
                          for i in insts}
    return res


def summarize(insts: list[Instance], res: dict, with_tests: bool, boot_rng=None) -> dict:
    ids = [(i.event_id, i.home) for i in insts]
    base = res[NEAREST.label]
    events = {lab: A.by_event(A.paired(ids, out, base)) for lab, out in res.items() if lab != NEAREST.label}
    out = {"instances": len(ids), "events": len({i.event_id for i in insts}),
           "nearest_kg_per_outage_hour": sum(base[k].carbon_kg for k in ids)
           / sum((i.end - i.start).total_seconds() / 3600 for i in insts),
           "policies": {lab: {"mean_saved_share": sum(e["saved_share"] for e in ev.values()) / len(ev),
                              "mean_saved_kg": sum(e["saved_kg"] for e in ev.values()) / len(ev),
                              "kg_per_outage_hour": sum(res[lab][k].carbon_kg for k in ids)
                              / sum((i.end - i.start).total_seconds() / 3600 for i in insts),
                              "mean_exposure_diff": sum(e["exposure_diff"] for e in ev.values()) / len(ev),
                              "mean_recovery_cost_min": sum(e["recovery_cost_min"] for e in ev.values()) / len(ev),
                              "mean_down_min": sum(e["down_min"] for e in ev.values()) / len(ev),
                              "mean_down_share_of_error_budget": sum(e["down_min"] for e in ev.values()) / len(ev) / A.ERROR_BUDGET_MIN,
                              **{f"frontier_{k}": v for k, v in A.frontier_point(ev).items()}}
                         for lab, ev in events.items()}}
    if with_tests:
        out["primary_tests"] = A.primary(events[LOWEST.label], events[BUDGET.label], boot_rng)
    return out, events


def commit() -> str:
    try:
        return subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    except OSError:
        return "not read"


def main(argv: list[str] | None = None) -> int:
    args = argv or sys.argv[1:]
    out_dir = args[0]
    part = args[args.index("--part") + 1] if "--part" in args else "primary"
    os.makedirs(out_dir, exist_ok=True)
    data = Data(DATA)
    p0 = Params()
    policies = [NEAREST, LOWEST, BUDGET, RANDOM, ORACLE]
    result: dict = {"part": part}
    if part == "primary":
        insts, skipped = data.instances(p0)
        result["skipped"] = skipped
        result["scenarios"] = {}
        per_instance = []
        for scn in SCENARIOS:
            res = run(data, insts, policies, scn, p0)
            for lab, outs in res.items():
                for (e, h), o in outs.items():
                    per_instance.append([scn.name, lab, e, h, f"{o.carbon_kg:.6f}", o.first, o.exposed, o.failovers,
                                         f"{o.recovery_min:g}", f"{o.down_min:g}", ";".join(o.path)])
            boot = stream("bootstrap") if scn.name == "primary" else None
            s, _ = summarize(insts, res, scn.name == "primary", boot)
            result["scenarios"][scn.name] = s
        with open(os.path.join(out_dir, "primary_instances.csv"), "w", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(["scenario", "policy", "event_id", "home", "carbon_kg_per_mw", "first", "exposed",
                        "failovers_after_first", "recovery_min", "down_min", "path"])
            w.writerows(per_instance)
        res_p = run(data, insts, [LOWEST], SCENARIOS[0], p0)
        res_o = run(data, insts, [LOWEST], SCENARIOS[4], p0)
        ids = [(i.event_id, i.home) for i in insts]
        result["decision_regret_kg_mean"] = sum(res_p[LOWEST.label][k].carbon_kg - res_o[LOWEST.label][k].carbon_kg
                                                for k in ids) / len(ids)
    elif part == "grid":
        insts, skipped = data.instances(p0)
        result["skipped"] = skipped
        result["scenarios"] = {}
        for scn in SCENARIOS:
            res = run(data, insts, [NEAREST] + GRID, scn, p0)
            s, _ = summarize(insts, res, False)
            result["scenarios"][scn.name] = s["policies"]
    elif part == "sensitivity":
        result["runs"] = {}
        for name, val in SENSITIVITY:
            p = replace(p0, **{name: val})
            insts, skipped = data.instances(p)
            res = run(data, insts, policies, SCENARIOS[0], p)
            s, _ = summarize(insts, res, False)
            result["runs"][f"{name}={val:g}"] = {"skipped": skipped, **s}
        insts, _ = data.instances(p0)
        for label, scn, keep in [
                ("avoid_started", replace(SCENARIOS[0], name="avoid_started", avoid_started=True), None),
                ("two_or_more_services", SCENARIOS[0], lambda r: int(data.events[r["event_id"]]["services_n"] or 0) >= 2),
                ("correlated_only", SCENARIOS[0], lambda r: r["scope"] == "multi_region"),
                ("isolated_only", SCENARIOS[0], lambda r: r["scope"] == "regional"),
                ("window_24h_or_less", SCENARIOS[0], lambda r: (parse_t(r["end"]) - parse_t(r["start"])) <= timedelta(hours=24)),
                ("without_report_79", SCENARIOS[0], lambda r: "79" not in data.events[r["event_id"]]["corpus_nos"].split(";"))]:
            sub, skipped = data.instances(p0, keep)
            if scn.avoid_started:
                ok = [i for i in sub if _covered_home(data, i)]
                if len(ok) < len(sub):
                    skipped["carbon missing at the home"] = len(sub) - len(ok)
                sub = ok
            res = run(data, sub, policies, scn, p0)
            s, _ = summarize(sub, res, False)
            result["runs"][label] = {"skipped": skipped, **s}
        for md in (15, 60):
            rows = data.rerule(md)
            sub, skipped = data.instances(p0, rows=rows)
            res = run(data, sub, policies, SCENARIOS[0], p0)
            s, _ = summarize(sub, res, False)
            result["runs"][f"minimum_duration={md}"] = {"skipped": skipped, **s}
        for name in ("standard", "assumed_11", "assumed_820"):
            path = os.path.join(out_dir, f"ci_{name}.csv.gz")
            if not os.path.exists(path):
                result["runs"][f"factors_{name}"] = {"not_run": f"{path} not built (python -m cfo.ci_variant)"}
                continue
            alt = Data(DATA, ci_file=path)
            sub, skipped = alt.instances(p0)
            res = run(alt, sub, policies, SCENARIOS[0], p0)
            s, _ = summarize(sub, res, False)
            result["runs"][f"factors_{name}"] = {"skipped": skipped, **s}
        path = os.path.join(out_dir, "neso_forecast.csv.gz")
        if not os.path.exists(path):
            result["runs"]["neso_forecast"] = {"not_run": f"{path} not built (python -m cfo.neso_forecast)"}
        else:
            with gzip.open(path, "rt", newline="") as fh:
                data.ci.neso = {parse_t(r["utc_start"]): float(r["forecast_g_per_kwh"]) for r in csv.DictReader(fh)}
            scn = replace(SCENARIOS[0], name="neso_forecast", forecast="neso")
            sub, skipped = data.instances(p0)
            ok = [i for i in sub if neso_covered(i, p0, data.ci)]
            if len(ok) < len(sub):
                skipped["NESO forecast missing for a decision hour"] = len(sub) - len(ok)
            res = run(data, ok, policies, scn, p0)
            s, _ = summarize(ok, res, False)
            base = run(data, ok, [LOWEST, BUDGET], SCENARIOS[0], p0)
            gb = [i for i in ok if any(c.zone == NESO_ZONE for c in i.candidates)]
            result["runs"]["neso_forecast"] = {
                "skipped": skipped, **s,
                "instances_with_a_gb_candidate": len(gb), "events_with_a_gb_candidate": len({i.event_id for i in gb}),
                "first_choice_differs_from_persistence": {
                    lab: sum(res[lab][(i.event_id, i.home)].first != base[lab][(i.event_id, i.home)].first for i in ok)
                    for lab in (LOWEST.label, BUDGET.label)},
                "path_differs_from_persistence": {
                    lab: sum(res[lab][(i.event_id, i.home)].path != base[lab][(i.event_id, i.home)].path for i in ok)
                    for lab in (LOWEST.label, BUDGET.label)}}
        result["notes"] = {
            "day_only_starts_removed": "no kept instance has a drawn start, so the run equals the primary run",
            "factors_standard": "the frozen factors on the source files read the day of the run; the baseline "
                                "for the two factor runs, so a source revision since Nov 16, 2026 does not move them",
            "neso_forecast": "deviation 10: a candidate in Great Britain takes NESO's published forecast for the "
                             "hour of the decision (NESO's own method, imports included), held over the window; "
                             "every other candidate keeps persistence, and carbon is counted on this study's signal"}
    elif part == "hours":
        insts, _ = data.instances(p0)
        result["events"] = hours_analysis(data, insts, p0)
    json.dump(result, open(os.path.join(out_dir, f"{part}.json"), "w"), indent=1, default=str)
    record = {"part": part, "commit": commit(), "utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
              "params": asdict(p0), "scenarios": [asdict(s) for s in SCENARIOS], "master_seed": MASTER,
              "streams": {n: int.from_bytes(hashlib.sha256(f"{MASTER}:{n}".encode()).digest()[:8], "big")
                          for n in ("random-policy", "bootstrap", "start-hour", "author-sample")},
              "inputs": {f: sha(os.path.join(DATA, f)) for f in INPUTS}}
    json.dump(record, open(os.path.join(out_dir, f"run_record_{part}.json"), "w"), indent=1)
    return 0


def hours_analysis(data: Data, insts: list[Instance], p: Params) -> dict:
    """Section 8: each event replayed at every hourly start of its own calendar year, duration and
    impaired set kept, co-failure counts as at the real decision time; hours without carbon are skipped."""
    by_ev: dict[str, list[Instance]] = {}
    for i in insts:
        by_ev.setdefault(i.event_id, []).append(i)
    out = {}
    scn = SCENARIOS[0]
    for eid, group in by_ev.items():
        ev_start = min(i.start for i in group)
        h = datetime(ev_start.year, 1, 1, tzinfo=timezone.utc)
        stop = datetime(ev_start.year + 1, 1, 1, tzinfo=timezone.utc)
        shares = {LOWEST.label: [], BUDGET.label: []}
        skipped = 0
        while h < stop:
            delta = h - ev_start
            moved = [shifted(i, delta) for i in group]
            if not all(_covered(data, m) for m in moved):
                skipped += 1
                h += timedelta(hours=1)
                continue
            for pol in (LOWEST, BUDGET):
                vals = []
                for m in moved:
                    cof = data.cofail_fn(m.provider, delta)
                    a = simulate(m, pol, scn, p, data.ci, cof)
                    b = simulate(m, NEAREST, scn, p, data.ci, cof)
                    vals.append((b.carbon_kg - a.carbon_kg) / b.carbon_kg)
                shares[pol.label].append(sum(vals) / len(vals))
            h += timedelta(hours=1)
        out[eid] = {"hours_run": len(shares[LOWEST.label]), "hours_skipped": skipped,
                    **{lab: _five(v) for lab, v in shares.items()}}
    return out


def _covered_home(data: Data, i: Instance) -> bool:
    h = floor_hour(i.start)
    while h < i.end:
        if not data.ci.has(i.home_zone, h):
            return False
        h += timedelta(hours=1)
    return True


def _covered(data: Data, i: Instance) -> bool:
    h = floor_hour(i.start) - timedelta(hours=1)
    while h < i.end:
        if not all(data.ci.has(c.zone, h) for c in i.candidates):
            return False
        h += timedelta(hours=1)
    return True


def _five(v: list[float]) -> dict:
    if not v:
        return {}
    import numpy as np
    q = np.percentile(v, [0, 25, 50, 75, 100])
    return {"mean": float(np.mean(v)), "min": q[0], "q1": q[1], "median": q[2], "q3": q[3], "max": q[4]}


if __name__ == "__main__":
    raise SystemExit(main())
