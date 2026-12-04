"""NESO's published forecast for Great Britain, for the forecast sensitivity run (preregistration
sections 3.2 and 5; deviation 10).

Usage: python -m cfo.neso_forecast OUT_DIR

Reads the national endpoint of the NESO Carbon Intensity API for every hour in which a kept instance
with a candidate in the GB zone may decide (the hour of its first decision to its end). The hourly
forecast is the mean of the hour's two half-hourly forecasts, equal weight, as section 3.2 weights the
mix; an hour lacking one is left out and never filled. Writes OUT_DIR/neso_forecast.csv.gz and
OUT_DIR/neso_forecast_check.json. NESO's forecast is on NESO's own method (its own factors, imports
included), not on this study's signal: the check file gives both means over the same hours.
"""
from __future__ import annotations

import csv
import gzip
import json
import os
import sys
import time
from collections import defaultdict
from datetime import datetime, timedelta, timezone

from .europe import _get, _hour
from .sim import HOUR, NESO_ZONE, Params, floor_hour

URL = "https://api.carbonintensity.org.uk/intensity/{}/{}"
FMT = "%Y-%m-%dT%H:%MZ"
MAX_SPAN = timedelta(days=13)   # the API takes at most 14 days a request


def decision_hours(inst, p: Params) -> list[datetime]:
    """Every hour start in which the instance may decide: the hour of the first decision up to its end."""
    h, out = floor_hour(inst.start + timedelta(minutes=p.detection)), []
    while h < inst.end:
        out.append(h)
        h += HOUR
    return out


def needed(data, p: Params) -> set[datetime]:
    insts, _ = data.instances(p)
    want: set[datetime] = set()
    for i in insts:
        if any(c.zone == NESO_ZONE for c in i.candidates):
            want.update(decision_hours(i, p))
    return want


def spans(hours: set[datetime]) -> list[tuple[datetime, datetime]]:
    """Runs of consecutive hours as (first hour, end of the last hour), none longer than MAX_SPAN."""
    out: list[tuple[datetime, datetime]] = []
    for h in sorted(hours):
        if out and out[-1][1] == h and h + HOUR - out[-1][0] <= MAX_SPAN:
            out[-1] = (out[-1][0], h + HOUR)
        else:
            out.append((h, h + HOUR))
    return out


def hourly(records: list[dict]) -> dict[str, tuple[float, float | None]]:
    """Hour start to (forecast, actual): both half-hours of an hour, equal weight. An hour lacking a
    half-hourly forecast is dropped; the actual is NESO's own estimate, kept for the record only."""
    fc: dict[str, dict[str, float]] = defaultdict(dict)
    ac: dict[str, dict[str, float]] = defaultdict(dict)
    for r in records:
        start = datetime.strptime(r["from"], FMT).replace(tzinfo=timezone.utc)
        i = r.get("intensity") or {}
        if i.get("forecast") is not None:
            fc[_hour(start)][r["from"]] = float(i["forecast"])
        if i.get("actual") is not None:
            ac[_hour(start)][r["from"]] = float(i["actual"])
    return {h: (sum(v.values()) / 2, sum(ac[h].values()) / 2 if len(ac[h]) == 2 else None)
            for h, v in fc.items() if len(v) == 2}


def main(argv: list[str] | None = None) -> int:
    from .run_sim import DATA, Data
    out_dir = (argv or sys.argv[1:])[0]
    os.makedirs(out_dir, exist_ok=True)
    data = Data(DATA)
    want = needed(data, Params())
    got: dict[str, tuple[float, float | None]] = {}
    for a, b in spans(want):
        recs = _get(URL.format(a.strftime(FMT), b.strftime(FMT)))["data"]
        got.update(hourly(recs))
        time.sleep(1)
    keep = sorted(h.strftime(FMT) for h in want if h.strftime(FMT) in got)
    missing = sorted(h.strftime(FMT) for h in want if h.strftime(FMT) not in got)
    with gzip.open(os.path.join(out_dir, "neso_forecast.csv.gz"), "wt", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["zone", "utc_start", "forecast_g_per_kwh", "neso_actual_g_per_kwh"])
        for h in keep:
            f, a = got[h]
            w.writerow([NESO_ZONE, h, f"{f:.1f}", "" if a is None else f"{a:.1f}"])
    study = [data.ci.t[NESO_ZONE][datetime.strptime(h, FMT).replace(tzinfo=timezone.utc)] for h in keep
             if datetime.strptime(h, FMT).replace(tzinfo=timezone.utc) in data.ci.t.get(NESO_ZONE, {})]
    check = {"built_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
             "source": "NESO Carbon Intensity API, national endpoint /intensity/{from}/{to}, field intensity.forecast",
             "hours_wanted": len(want), "hours_with_forecast": len(keep), "hours_missing": missing,
             "forecast_mean_g_per_kwh": round(sum(got[h][0] for h in keep) / len(keep), 1) if keep else None,
             "study_signal_hours": len(study),
             "study_signal_mean_g_per_kwh": round(sum(study) / len(study), 1) if study else None}
    json.dump(check, open(os.path.join(out_dir, "neso_forecast_check.json"), "w"), indent=1)
    print(json.dumps(check))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
