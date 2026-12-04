"""The failover model and the policies of preregistration sections 4 to 6.

One event-home instance is simulated under one policy and one scenario. Times inside an instance are
minutes from the instance start (floats, since steering may be 0.5 minute). Carbon is integrated
exactly over UTC hours, inside which both the hourly intensity and the load are constant.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import numpy as np

HOUR = timedelta(hours=1)
NESO_ZONE = "GB"   # the one zone with NESO's published forecast (sections 3.2 and 5; deviation 10)


@dataclass(frozen=True)
class Params:
    """Section 4. Primary values; the sensitivity column changes one field at a time."""
    detection: float = 5.0
    steering: float = 1.0
    promotion: float = 2.0      # data promotion, replica present
    restore: float = 60.0       # data restore, no replica
    scale_round: float = 3.0    # each round adds 25 percent of the displaced load
    scale_step: float = 0.25
    pue: float = 1.2
    route: float = 1.5
    bound_ms: float = 50.0


@dataclass(frozen=True)
class Scenario:
    """Section 6. Primary: flat load, full headroom, a replica everywhere, persistence forecast."""
    name: str = "primary"
    headroom: str = "full"        # "full", or "half_elsewhere": full in the nearest region, half elsewhere
    replica: str = "all"          # "all", or "nearest_only"
    load: str = "flat"            # "flat", or "diurnal"
    forecast: str = "persistence"  # "persistence", "oracle", or "neso" (Great Britain only, sensitivity)
    avoid_started: bool = False   # sensitivity: also avoid regions whose impairment began before the decision


@dataclass(frozen=True)
class Policy:
    name: str                     # nearest, lowest_carbon, budget, random, oracle
    beta: float = 1.0
    kappa: float = 0.0
    m: float | None = 0           # None: no co-failure bound

    @property
    def label(self) -> str:
        if self.name != "budget":
            return self.name
        m = "none" if self.m is None else f"{self.m:g}"
        return f"budget(beta={self.beta:g},kappa={self.kappa:g},m={m})"


NEAREST, LOWEST, BUDGET = Policy("nearest"), Policy("lowest_carbon"), Policy("budget")
RANDOM, ORACLE = Policy("random"), Policy("oracle")


@dataclass
class Cand:
    region: str
    zone: str
    latency_ms: float


@dataclass
class Instance:
    """One event-home instance of the primary analysis, with what the simulator needs."""
    event_id: str
    home: str
    start: datetime
    end: datetime
    candidates: list[Cand]                                    # sorted by region code
    impaired: dict[str, datetime] = field(default_factory=dict)  # impaired candidate -> its own start
    home_tz: str = "UTC"
    provider: str = ""
    home_zone: str = ""     # where the load stays if no candidate is left at the first decision

    @property
    def minutes(self) -> float:
        return (self.end - self.start).total_seconds() / 60


class Carbon:
    """Hourly intensity by zone, keyed by the UTC start of the hour."""

    def __init__(self, table: dict[str, dict[datetime, float]], neso: dict[datetime, float] | None = None):
        self.t = table
        self.neso = neso or {}   # NESO's published forecast for Great Britain by hour start (deviation 10)

    def at(self, zone: str, hour: datetime) -> float:
        return self.t[zone][hour]

    def has(self, zone: str, hour: datetime) -> bool:
        return hour in self.t.get(zone, {})


def floor_hour(d: datetime) -> datetime:
    return d.replace(minute=0, second=0, microsecond=0)


def load_mw(scn: Scenario, tz: str, hour: datetime) -> float:
    """Section 6: 1 MW, or 1 + 0.3 cos(2 pi (h - 14) / 24) at the home's local hour h."""
    if scn.load == "flat":
        return 1.0
    h = hour.astimezone(ZoneInfo(tz)).hour
    return 1.0 + 0.3 * math.cos(2 * math.pi * (h - 14) / 24)


def carbon_kg(inst: Instance, zone: str, a: datetime, b: datetime, scn: Scenario, p: Params,
              ci: Carbon) -> float:
    """kg CO2eq for the load at one zone from a to b: MW x PUE x gCO2eq/kWh x hours (1 MWh = 1000 kWh)."""
    total, t = 0.0, a
    while t < b:
        h = floor_hour(t)
        nxt = min(b, h + HOUR)
        hours = (nxt - t).total_seconds() / 3600
        total += load_mw(scn, inst.home_tz, h) * p.pue * ci.at(zone, h) * hours  # MWh x g/kWh = kg
        t = nxt
    return total


def headroom(inst: Instance, c: Cand, scn: Scenario) -> float:
    if scn.headroom == "full" or c.region == nearest_static(inst).region:
        return 1.0
    return 0.5


def replica(inst: Instance, c: Cand, scn: Scenario) -> bool:
    return scn.replica == "all" or c.region == nearest_static(inst).region


def nearest_static(inst: Instance) -> Cand:
    """The home's nearest candidate, which the secondary scenarios name 'the nearest region'."""
    return min(inst.candidates, key=lambda c: (c.latency_ms, c.region))


def recovery_min(inst: Instance, c: Cand, scn: Scenario, p: Params) -> float:
    """Section 4: detection + steering + scale-up when headroom is short + promotion or restore."""
    short = max(0.0, 1.0 - headroom(inst, c, scn))
    rounds = math.ceil(round(short / p.scale_step, 9))
    data = p.promotion if replica(inst, c, scn) else p.restore
    return p.detection + p.steering + rounds * p.scale_round + data


def forecast(inst: Instance, c: Cand, t: datetime, scn: Scenario, p: Params, ci: Carbon) -> float:
    """Persistence: the last hour that ended at or before t, held over the window. Oracle: realized carbon.
    NESO (deviation 10): a candidate in Great Britain takes NESO's published forecast for the hour of the
    decision, held over the window as persistence is; every other candidate keeps persistence."""
    if scn.forecast == "oracle":
        return carbon_kg(inst, c.zone, t, inst.end, scn, p, ci)
    if scn.forecast == "neso" and c.zone == NESO_ZONE:
        return ci.neso[floor_hour(t)]
    return ci.at(c.zone, floor_hour(t) - HOUR)


def neso_covered(inst: Instance, p: Params, ci: Carbon) -> bool:
    """The NESO run reads a forecast at every decision: with a candidate in Great Britain, every hour
    from the hour of the first decision to the end must have one. A missing hour is never filled."""
    if not any(c.zone == NESO_ZONE for c in inst.candidates):
        return True
    h = floor_hour(inst.start + timedelta(minutes=p.detection))
    while h < inst.end:
        if h not in ci.neso:
            return False
        h += HOUR
    return True


def realized(inst: Instance, c: Cand, t: datetime, scn: Scenario, p: Params, ci: Carbon) -> float:
    return carbon_kg(inst, c.zone, t, inst.end, scn, p, ci)


def choose(policy: Policy, inst: Instance, healthy: list[Cand], t: datetime, scn: Scenario, p: Params,
           ci: Carbon, cofail, rng: np.random.Generator | None) -> Cand:
    by_lat = sorted(healthy, key=lambda c: (c.latency_ms, c.region))
    near = by_lat[0]
    if policy.name == "nearest":
        return near
    if policy.name == "random":
        pool = sorted(healthy, key=lambda c: c.region)
        return pool[int(rng.integers(0, len(pool)))]
    if policy.name == "oracle":
        outside = [c for c in healthy if c.region not in inst.impaired]
        if not outside:
            return near
        return min(outside, key=lambda c: (realized(inst, c, t, scn, p, ci), c.latency_ms, c.region))
    pool = healthy
    if policy.name == "budget":
        r_n, k_n = recovery_min(inst, near, scn, p), cofail(inst.home, near.region, t)
        pool = [c for c in healthy
                if recovery_min(inst, c, scn, p) <= policy.beta * r_n + 1e-9
                and 1.0 <= (1 + policy.kappa) * headroom(inst, c, scn) + 1e-9
                and (policy.m is None or cofail(inst.home, c.region, t) <= k_n + policy.m)]
        if not pool:
            return near
    return min(pool, key=lambda c: (forecast(inst, c, t, scn, p, ci), c.latency_ms, c.region))


@dataclass
class Outcome:
    carbon_kg: float          # per MW of IT load at flat load
    first: str
    exposed: int              # first destination in the impaired set
    failovers: int            # failovers after the first
    recovery_min: float       # minutes spent recovering, ended or cut by the outage end
    down_min: float           # unavailable minutes: recovery plus no candidate left
    path: list[str]


def simulate(inst: Instance, policy: Policy, scn: Scenario, p: Params, ci: Carbon, cofail,
             rng: np.random.Generator | None = None) -> Outcome:
    T = inst.minutes
    left = {inst.home}
    t_fail, t_first = 0.0, p.detection
    segs: list[tuple[float, str]] = []      # (from minute, zone) of the assigned load
    path: list[str] = []
    rec = down = 0.0
    first = None
    while True:
        t_dec = t_fail + p.detection
        if t_dec >= T:                     # the outage ended before the decision
            down += T - t_fail
            break
        when = inst.start + timedelta(minutes=t_dec)
        healthy = [c for c in inst.candidates if c.region not in left]
        if scn.avoid_started:
            healthy = [c for c in healthy if not (c.region in inst.impaired and inst.impaired[c.region] < when)]
        if not healthy:                    # unavailable to the end; the load stays where it was
            down += T - t_fail
            if not segs:                   # no candidate at the first decision: the load stays at home
                segs.append((t_dec, inst.home_zone))
            break
        d = choose(policy, inst, healthy, when, scn, p, ci, cofail, rng)
        if first is None:
            first = d
        path.append(d.region)
        segs.append((t_dec, d.zone))
        r_end = t_fail + recovery_min(inst, d, scn, p)
        rec += min(r_end, T) - t_fail
        down += min(r_end, T) - t_fail
        if d.region in inst.impaired:
            own = (inst.impaired[d.region] - inst.start).total_seconds() / 60
            t_d = max(r_end, own)
            if t_d < T:                    # the destination fails before the outage ends
                left.add(d.region)
                t_fail = t_d
                continue
        break
    kg = 0.0
    for i, (a, z) in enumerate(segs):
        b = segs[i + 1][0] if i + 1 < len(segs) else T
        if b > a:
            kg += carbon_kg(inst, z, inst.start + timedelta(minutes=a), inst.start + timedelta(minutes=b), scn, p, ci)
    if first is None:                      # only when a policy may avoid every candidate (avoid_started)
        return Outcome(kg, "", 0, 0, rec, down, path)
    return Outcome(kg, first.region, int(first.region in inst.impaired), len(path) - 1, rec, down, path)


def shifted(inst: Instance, delta: timedelta) -> Instance:
    """The hour analysis of section 8: the same instance moved in time, impaired set kept."""
    return replace(inst, start=inst.start + delta, end=inst.end + delta,
                   impaired={k: v + delta for k, v in inst.impaired.items()})
