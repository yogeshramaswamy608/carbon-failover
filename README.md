# carbon-failover

Code and data pipeline for the study "Carbon-Aware Failover Without Losing Reliability" (Yogesh Ramaswamy).

The study asks where traffic should go when a cloud region fails, if carbon is one of the criteria: how much carbon a carbon-aware failover saves against a nearest-region failover, and what it costs in recovery time and in exposure to a correlated second failure.

## Status

The study design is `docs/preregistration.md` (version 1), with the outage coding rules in `docs/event_codebook.md` and the coding instruction in `docs/coding_prompt.md`. After three separate reviews (`docs/ai_use.md`) it was frozen on Mon Nov 16, 2026 by commit d2a9a50, which adds `prereg_hashes.txt` with the SHA-256 of those three files and `src/cfo/factors.py`. The same four files are deposited on Zenodo: https://doi.org/10.5281/zenodo.24275704. Any change after the freeze is listed in `docs/deviations.md`. The count of the primary analysis is fixed in `docs/counts.md` (86 events). The test bed check of section 9 is in `testbed/RESULTS.md`. The simulator, the policies and the analysis are in `src/cfo/sim.py`, `src/cfo/analysis.py` and `src/cfo/run_sim.py`, tested on made-up events first. The results on the outage events are in `results/` (summary: `results/README.md`), every part run from one commit. The forecast run of sections 3.2 and 5 was added on Fri Dec 4, 2026, after the other results (deviation 10); no earlier result changed.

Running the study: `python -m cfo.run_sim results --part primary` (then `grid`, `hours`; `python -m cfo.ci_variant results data/eia` and `python -m cfo.neso_forecast results` before `sensitivity`).

## Data pipeline

1. `scripts/fetch_eia930.sh data/eia` downloads the EIA-930 hourly balance files, 2018 to 2026.
2. `python -m cfo.eia data/eia/*.csv > ci.csv` writes hourly production-based carbon intensity per balancing authority, each hour labelled by its start in UTC.

Emission factors are the lifecycle medians of IPCC AR5 WG III Annex III, Table A.III.2 (see `src/cfo/factors.py`); fuels the table does not list are marked ASSUMED there and varied in the sensitivity runs. Storage output is excluded, and imports are not traced.

Third-party data keeps its own license and is not redistributed here; the scripts fetch it. One table built from it is kept beside the results: `results/neso_forecast.csv.gz`, hourly means of NESO's published forecast (CC BY 4.0, National Energy System Operator), for the hours the forecast run reads.

## Licenses

Code: Apache License 2.0 (`LICENSE`). The design documents in `docs/` and the data created for this study: Creative Commons Attribution 4.0.

## Assistance

The author approved the data sources and the test bed, confirmed the primary values of the recovery model, the availability target and the visibility assumption against his production experience (Mon Nov 16, 2026), codes the blind sample of the outage coding, reads the results and the paper before submission, and is responsible for every claim. The author rewrote the manuscript line by line and approved every change to the main branch by merging its pull request.

**AI use.** Claude (Anthropic) drafted the design and the text, reviewed the design three times before the freeze, wrote and ran the code and the test bed, and coded the outage events; `docs/ai_use.md` lists each use.
