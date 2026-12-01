"""The "author-sample" draws of preregistration sections 3.1 and 10.

Usage: python -m cfo.author_sample CODED_CSV OUT_DIR

CODED_CSV holds the 271 kept reports in the row order of corpus.csv (dataset/coded.csv does).
Writes OUT_DIR/author_sample.csv (the first draw, 10 per provider) and OUT_DIR/author_sample_2.csv
(the fresh sample: the same stream continued, reports drawn before left out, and every report that is
left taken in row order when fewer than 10 are). Columns: draw_order, provider, corpus_no, link.
"""
from __future__ import annotations

import csv
import os
import sys

from .eligibility import stream

PROVIDERS = ("aws", "azure", "gcp")  # AWS, Azure, Google Cloud (section 10)
SIZE = 10


def draws(rows: list[dict]) -> tuple[list[dict], list[dict]]:
    nums = {p: [r["corpus_no"] for r in rows if r["provider"] == p] for p in PROVIDERS}
    rng = stream("author-sample")
    first: list[tuple[str, str]] = []
    for p in PROVIDERS:
        first += [(p, str(x)) for x in rng.choice(nums[p], size=SIZE, replace=False)]
    second: list[tuple[str, str]] = []
    for p in PROVIDERS:
        left = [n for n in nums[p] if (p, n) not in first]
        pick = left if len(left) < SIZE else [str(x) for x in rng.choice(left, size=SIZE, replace=False)]
        second += [(p, n) for n in pick]
    link = {r["corpus_no"]: r.get("link", "") for r in rows}

    def table(pairs: list[tuple[str, str]]) -> list[dict]:
        return [{"draw_order": k, "provider": p, "corpus_no": n, "link": link[n]} for k, (p, n) in enumerate(pairs, 1)]

    return table(first), table(second)


def main(argv: list[str] | None = None) -> int:
    coded, out = (argv or sys.argv[1:])[:2]
    os.makedirs(out, exist_ok=True)
    rows = list(csv.DictReader(open(coded, newline="")))
    for name, tab in zip(("author_sample.csv", "author_sample_2.csv"), draws(rows)):
        with open(os.path.join(out, name), "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=["draw_order", "provider", "corpus_no", "link"])
            w.writeheader()
            w.writerows(tab)
        print(f"{name}: {len(tab)} reports")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
