"""Carbon tables for the factor sensitivity of section 8: every ASSUMED factor set to 11 and to 820 gCO2eq/kWh.

Usage: python -m cfo.ci_variant OUT_DIR EIA_DIR

Builds, for the hours the kept instances read (each candidate zone, the hour before the start to the end),
three tables from the same source files read today: "standard" (factors.py as frozen), "assumed_11" and
"assumed_820". The standard table is compared with dataset/ci_hourly.csv.gz hour by hour, so a source
revision since Mon Nov 16, 2026 is counted, not hidden. Writes OUT_DIR/ci_<name>.csv.gz and
OUT_DIR/ci_variant_check.json.
"""
from __future__ import annotations

import csv
import gzip
import json
import os
import sys
import time
import urllib.request
from collections import defaultdict
from datetime import datetime, timedelta, timezone

from . import europe
from .eia import _num, fuel_columns, hour_start
from .factors import AR5_MEDIAN, ASSUMED, FACTORS, STORAGE
from .sim import Params

SETS = {"standard": FACTORS,
        "assumed_11": {**AR5_MEDIAN, **{k: 11.0 for k in ASSUMED}},
        "assumed_820": {**AR5_MEDIAN, **{k: 820.0 for k in ASSUMED}}}
EIA_URL = "https://www.eia.gov/electricity/gridmonitor/sixMonthFiles/EIA930_BALANCE_{}_{}.csv"
EUROPE = {"AT", "BE", "CH", "DE", "DK", "ES", "FI", "FR", "IE", "IT", "NL", "NO", "PL", "SE"}


def sources(zone: str) -> list[tuple[str, str, str]]:
    """Table zone to (source zone, from hour, to hour); "A>B@T" takes A before T and B from T."""
    if ">" in zone:
        a, rest = zone.split(">")
        b, at = rest.split("@")
        return [(a, "", at), (b, at, "9999")]
    return [(zone, "", "9999")]


def needed(data) -> dict[str, set[str]]:
    """Source zone to the hours (UTC start, ISO) the kept instances read."""
    want: dict[str, set[str]] = defaultdict(set)
    insts, _ = data.instances(Params())
    for i in insts:
        h = i.start.replace(minute=0, second=0, microsecond=0) - timedelta(hours=1)
        hours = []
        while h < i.end:
            hours.append(h.strftime("%Y-%m-%dT%H:%MZ"))
            h += timedelta(hours=1)
        for c in i.candidates:
            for src, lo, hi in sources(c.zone):
                want[src].update(x for x in hours if lo <= x < hi)
    return want


def eia_file(eia_dir: str, year: int, half: str) -> str:
    path = os.path.join(eia_dir, f"EIA930_BALANCE_{year}_{half}.csv")
    if not (os.path.exists(path) and os.path.getsize(path) > 0):
        os.makedirs(eia_dir, exist_ok=True)
        req = urllib.request.Request(EIA_URL.format(year, half), headers={"User-Agent": "carbon-failover"})
        with urllib.request.urlopen(req, timeout=600) as r, open(path + ".part", "wb") as fh:
            while chunk := r.read(1 << 20):
                fh.write(chunk)
        os.replace(path + ".part", path)
    return path


def eia_rows(path: str, want: dict[str, set[str]]) -> dict[str, dict[tuple[str, str], float]]:
    """One pass over a balance file: intensity under each factor set for the wanted hours (eia.rows' rule)."""
    out = {n: {} for n in SETS}
    with open(path, newline="", encoding="utf-8-sig") as fh:
        r = csv.reader(fh)
        header = next(r)
        ba, utc = header.index("Balancing Authority"), header.index("UTC Time at End of Hour")
        cols = fuel_columns(header)
        for row in r:
            if row[ba] not in want:
                continue
            h = hour_start(row[utc])
            if h not in want[row[ba]]:
                continue
            gen, em = 0.0, defaultdict(float)
            for i, fuel in cols.items():
                if fuel in STORAGE:
                    continue
                mw = _num(row[i])
                if mw > 0:
                    gen += mw
                    for n, f in SETS.items():
                        em[n] += mw * f[fuel]
            if gen > 0:
                for n in SETS:
                    out[n][(row[ba], h)] = em[n] / gen
    return out


def month_bounds(ym: str) -> tuple[str, str]:
    y, m = int(ym[:4]), int(ym[5:7])
    return f"{y}-{m:02d}-01T00:00Z", f"{y + (m == 12)}-{m % 12 + 1:02d}-01T00:00Z"


def build(data, eia_dir: str) -> tuple[dict[str, dict[tuple[str, str], float]], dict]:
    want = needed(data)
    tables: dict[str, dict[tuple[str, str], float]] = {n: {} for n in SETS}
    log: dict = {"eia_files": [], "europe_months": 0, "neso_windows": 0}
    us = {z: hs for z, hs in want.items() if z not in EUROPE and z != "GB"}
    halves = sorted({(int(h[:4]), "Jan_Jun" if int(h[5:7]) <= 6 else "Jul_Dec") for hs in us.values() for h in hs})
    for y, half in halves:
        part = eia_rows(eia_file(eia_dir, y, half), us)
        for n in SETS:
            tables[n].update(part[n])
        log["eia_files"].append(f"{y}_{half}")
    for z in sorted(set(want) & EUROPE):
        for ym in sorted({h[:7] for h in want[z]}):
            a, b = month_bounds(ym)
            d = europe._get(europe.EC_URL.format(z.lower(), a, b))
            for n, f in SETS.items():
                for h, (ci, _) in europe.ec_hours(d, f).items():
                    if h in want[z]:
                        tables[n][(z, h)] = ci
            log["europe_months"] += 1
            time.sleep(1)
    if "GB" in want:
        days = sorted({h[:10] for h in want["GB"]})
        chunks, cur = [], None
        for d in days:
            t = datetime.strptime(d, "%Y-%m-%d").replace(tzinfo=timezone.utc)
            if cur and t < cur[1]:
                continue
            cur = (t, t + timedelta(days=14))
            chunks.append(cur)
        for a, b in chunks:
            recs = europe._get(europe.NESO_URL.format(a.strftime("%Y-%m-%dT%H:%MZ"), b.strftime("%Y-%m-%dT%H:%MZ")))["data"]
            for n, f in SETS.items():
                for h, ci in europe.neso_hours(recs, f).items():
                    if h in want["GB"]:
                        tables[n][("GB", h)] = ci
            log["neso_windows"] += 1
            time.sleep(1)
    log["source_hours_wanted"] = sum(len(v) for v in want.values())
    return tables, log


def to_table_zones(src: dict[tuple[str, str], float], zones: set[str]) -> dict[tuple[str, str], str]:
    out = {}
    for z in zones:
        for s, lo, hi in sources(z):
            for (sz, h), ci in src.items():
                if sz == s and lo <= h < hi:
                    out[(z, h)] = f"{ci:.1f}"
    return out


def main(argv: list[str] | None = None) -> int:
    from .run_sim import Data
    out_dir, eia_dir = (argv or sys.argv[1:])[:2]
    os.makedirs(out_dir, exist_ok=True)
    data = Data()
    tables, log = build(data, eia_dir)
    zones = {r["zone"] for r in data.regions.values()}
    written = {}
    for n in SETS:
        rows = to_table_zones(tables[n], zones)
        with gzip.open(os.path.join(out_dir, f"ci_{n}.csv.gz"), "wt", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(["zone", "utc_start", "ci_g_per_kwh"])
            for (z, h), ci in sorted(rows.items()):
                w.writerow([z, h, ci])
        written[n] = rows
    same = diff = missing = 0
    worst = 0.0
    for (z, h), ci in written["standard"].items():
        t = datetime.strptime(h, "%Y-%m-%dT%H:%MZ").replace(tzinfo=timezone.utc)
        if not data.ci.has(z, t):
            missing += 1
            continue
        d = abs(float(ci) - data.ci.at(z, t))
        worst = max(worst, d)
        if d <= 0.05 + 1e-9:
            same += 1
        else:
            diff += 1
    log.update({"rows": {n: len(v) for n, v in written.items()}, "standard_equal_to_dataset": same,
                "standard_differs": diff, "standard_hour_not_in_dataset": missing,
                "largest_difference_g_per_kwh": round(worst, 1),
                "built_utc": datetime.now(timezone.utc).isoformat(timespec="seconds")})
    json.dump(log, open(os.path.join(out_dir, "ci_variant_check.json"), "w"), indent=1)
    print(json.dumps(log))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
