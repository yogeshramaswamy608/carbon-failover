"""The analysis of preregistration sections 7 and 8.

Input: per-instance outcomes of each policy on the same instances. The unit is the event: the paired
differences of an event's instances are averaged first.
"""
from __future__ import annotations

import math
from collections import defaultdict

import numpy as np
from scipy import stats

from .sim import Outcome

ERROR_BUDGET_MIN = 0.0005 * 365.2425 * 24 * 60 / 12   # 99.95 percent of an average month: 21.9 minutes
BUDGET_COST_MIN = 2.0                                  # section 8, RQ3 (ASSUMED there)
MIN_EVENTS = 30
N_BOOT = 10_000


def paired(inst_ids: list[tuple[str, str]], pol: dict[tuple[str, str], Outcome],
           base: dict[tuple[str, str], Outcome]) -> list[dict]:
    """Per instance, a policy against the nearest-region policy on the same instance (section 7)."""
    rows = []
    for k in inst_ids:
        a, b = pol[k], base[k]
        rows.append({"event_id": k[0], "home": k[1],
                     "saved_share": (b.carbon_kg - a.carbon_kg) / b.carbon_kg,
                     "saved_kg": b.carbon_kg - a.carbon_kg,
                     "exposure_diff": a.exposed - b.exposed,
                     "recovery_cost_min": a.recovery_min - b.recovery_min,
                     "down_min": a.down_min,
                     "second_failover": int(a.failovers > 0)})
    return rows


def by_event(rows: list[dict]) -> dict[str, dict]:
    """Event means of the instance differences; an event is within budget (RQ3) when none of its
    instances needed a second failover and its recovery-time cost is at most 2 minutes."""
    g: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        g[r["event_id"]].append(r)
    out = {}
    for e, rs in sorted(g.items()):
        m = {k: float(np.mean([r[k] for r in rs])) for k in
             ("saved_share", "saved_kg", "exposure_diff", "recovery_cost_min", "down_min")}
        m["instances"] = len(rs)
        m["within_budget"] = int(not any(r["second_failover"] for r in rs) and m["recovery_cost_min"] <= BUDGET_COST_MIN + 1e-9)
        out[e] = m
    return out


def hodges_lehmann(x: np.ndarray) -> float:
    """One-sample Hodges-Lehmann estimate: the median of the Walsh averages."""
    i, j = np.triu_indices(len(x))
    return float(np.median((x[i] + x[j]) / 2))


def rank_biserial(x: np.ndarray) -> float:
    """Matched-pairs rank-biserial correlation over the nonzero differences."""
    nz = x[x != 0]
    if len(nz) == 0:
        return 0.0
    r = stats.rankdata(np.abs(nz))
    return float((r[nz > 0].sum() - r[nz < 0].sum()) / r.sum())


def compare(x: np.ndarray, kind: str, idx: np.ndarray, tests: bool) -> dict:
    """One comparison of section 8. kind: 'carbon' (Wilcoxon) or 'exposure' (exact sign test).
    idx: the bootstrap draw of this comparison, shape (10000, n)."""
    n = len(x)
    nz = int(np.count_nonzero(x))
    boot_mean = x[idx].mean(axis=1)
    res = {"events": n, "nonzero": nz, "nonzero_share": nz / n if n else math.nan,
           "mean": float(x.mean()), "mean_ci": [float(v) for v in np.percentile(boot_mean, [2.5, 97.5])],
           "p": None, "statistic": None}
    if kind == "carbon":
        res["hodges_lehmann"] = hodges_lehmann(x)
        hl = np.array([hodges_lehmann(x[row]) for row in idx])
        res["hodges_lehmann_ci"] = [float(v) for v in np.percentile(hl, [2.5, 97.5])]
        res["rank_biserial"] = rank_biserial(x)
    if not tests:
        return res
    if nz == 0:
        res["note"] = "no nonzero difference: reported as such, not significant"
        res["p"] = 1.0
        return res
    if kind == "carbon":
        w = stats.wilcoxon(x, zero_method="wilcox", method="auto")
        res["statistic"], res["p"] = float(w.statistic), float(w.pvalue)
    else:
        k = int((x > 0).sum())
        b = stats.binomtest(k, nz, 0.5, alternative="two-sided")
        res["statistic"], res["p"] = k, float(b.pvalue)
    return res


def holm(ps: list[float | None], alpha: float = 0.05) -> list[dict]:
    """Holm's step-down correction at a family-wise alpha."""
    order = sorted(range(len(ps)), key=lambda i: (ps[i] is None, ps[i] if ps[i] is not None else 1))
    m = len(ps)
    run, stop = 0.0, False
    out = [{} for _ in ps]
    for rank, i in enumerate(order):
        p = ps[i]
        if p is None:
            out[i] = {"p_holm": None, "reject": False}
            continue
        run = max(run, min(1.0, (m - rank) * p))
        if p > alpha / (m - rank):
            stop = True
        out[i] = {"p_holm": run, "reject": not stop}
    return out


def primary(events_lc: dict[str, dict], events_bb: dict[str, dict], rng: np.random.Generator) -> dict:
    """The four comparisons of section 8, bootstrap draws in the registered order."""
    ids = sorted(events_lc)
    assert ids == sorted(events_bb)
    n = len(ids)
    tests = n >= MIN_EVENTS
    plan = [("lowest_carbon", "carbon", events_lc, "saved_share"),
            ("lowest_carbon", "exposure", events_lc, "exposure_diff"),
            ("budget", "carbon", events_bb, "saved_share"),
            ("budget", "exposure", events_bb, "exposure_diff")]
    out = []
    for pol, kind, ev, key in plan:
        idx = rng.integers(0, n, size=(N_BOOT, n))
        x = np.array([ev[e][key] for e in ids], dtype=float)
        out.append({"policy": pol, "outcome": kind, **compare(x, kind, idx, tests)})
    if tests:
        for r, h in zip(out, holm([r["p"] for r in out])):
            r.update(h)
    return {"events": n, "tests": tests, "comparisons": out}


def frontier_point(ev: dict[str, dict]) -> dict:
    """RQ3: mean carbon saved against the share of events within budget."""
    v = list(ev.values())
    return {"mean_saved_share": float(np.mean([e["saved_share"] for e in v])),
            "within_budget_share": float(np.mean([e["within_budget"] for e in v])),
            "events": len(v)}
