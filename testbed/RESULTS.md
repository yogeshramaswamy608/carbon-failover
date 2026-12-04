# Test bed results, full run of Tue Dec 1, 2026

Section 9 of the preregistration, 10 repeats per cell. Workflow `testbed`, run 46758167263 (testbed #8), started by hand on Tue Dec 1, 2026, 2:17pm Pacific, on branch `fix/transitive-merge-and-fixed-count` at commit c7fb336, whose files equal those of main fb8041e. One standard GitHub-hosted Linux runner. The run succeeded in 1 hour 26 minutes 10 seconds; its one warning was GitHub's notice that two actions run on Node.js 24 in place of Node.js 20.

Results: `results_2026-12-01.json`, 40 rows, no row with an error. GitHub keeps the run's own copy as the artifact `testbed_results`. The file here was rebuilt from the 40 result lines that `run.py` printed in the run's log, read on Thu Dec 3, 2026; the SHA-256 of those 40 lines, joined by newlines, is c50f34f54f84220ef8ca135ba184b59280d9e6652706700f45cc1ad6c3608fea in the log and in the rebuild.

## Medians and interquartile ranges over the 10 repeats

Times in seconds, latency in milliseconds. Interquartile range (IQR) is the 25th to 75th percentile, NumPy's default linear method.

| Cell | Detection | Steering | Scale-up | Recovery | Destination median latency |
|---|---|---|---|---|---|
| Near, full headroom | 7.81 (7.77 to 7.84) | 0.00 | 0.00 | 7.80 (7.80 to 7.80) | 11.3 |
| Near, half headroom | 7.74 (7.69 to 7.77) | 0.00 | 2.16 (1.98 to 2.29) | 7.70 (7.70 to 7.77) | 11.3 |
| Far, full headroom | 7.72 (7.62 to 7.79) | 0.00 | 0.00 | 7.75 (7.60 to 7.80) | 41.3 |
| Far, half headroom | 7.81 (7.65 to 7.83) | 0.00 | 2.52 (2.33 to 2.58) | 7.80 (7.62 to 7.80) | 41.5 |

The home cluster's median latency before the failure was 0.99 to 1.56 milliseconds across the 40 repeats. Each repeat sent 8,246 to 8,568 requests.

## The two checks of section 9

First check, no term missing: measured recovery equals the sum of detection, steering and scale-up within the measured IQR.

| Cell | Median of the sum | Median recovery | Difference | Recovery IQR | Holds |
|---|---|---|---|---|---|
| Near, full headroom | 7.81 | 7.80 | 0.01 | 0.00 | Within the measure's 0.1-second step, not within the IQR |
| Far, full headroom | 7.72 | 7.75 | 0.03 | 0.20 | Yes |
| Near, half headroom | 9.92 | 7.70 | 2.22 | 0.07 | No |
| Far, half headroom | 10.21 | 7.80 | 2.41 | 0.17 | No |

With full headroom, recovery equals detection plus steering in every one of the 20 repeats to within 0.1 second, the step at which `run.py` scans for the recovery window. The near cell's IQR is zero because all ten recoveries read 7.80 seconds on that step.

With half headroom the check fails in both cells. Recovery comes before the scale-up ends, because two replicas of the echo server carry 100 requests per second, so the test bed does not reproduce a capacity shortfall. The pilot found the same (`PILOT.md`). Under section 9 this is named as a limit of the model, not a missing term: the scale-up term of section 4 models node start and readiness for a destination that lacks capacity, which kind does not reproduce. `recovered()` in `run.py` takes a `not_before` argument that it does not use; the measure follows the definition of section 9, which does not wait for the scale-up, so no result changes.

Second check, destination does not matter: recovery into the far cluster does not differ from recovery into the near cluster by more than the IQR.

| Headroom | Far minus near, median recovery | Near IQR | Far IQR |
|---|---|---|---|
| Full | -0.05 | 0.00 | 0.20 |
| Half | 0.10 | 0.07 | 0.17 |

The difference is within the far cell's IQR at both levels, and outside the near cell's IQR at both. Section 9 names "that range" without saying which cell's range, so both are reported. In seconds, near and far recover within 0.1 second of each other, as the model assumes when it gives every destination the same recovery time.

## Other readings

Steering reads 0.00 in all 40 repeats: Envoy's priority failover sends every request to the destination from the ejection, as in the pilot. The steering measure takes the start of the first 1-second window after ejection with 99 percent of requests at the destination, so 0.00 means that window started at the ejection.

Detection is three failed checks 2 seconds apart with a 1-second timeout, about 7.8 seconds. One repeat stands out: far, full headroom, repeat 6, detected in 8.87 seconds and recovered in 8.80, one more health-check interval than the others. It is kept, as every repeat is.

The added delays hold: the destination answered about 10 milliseconds (near) and 40 milliseconds (far) slower than the home cluster.

The test bed replaces no value of section 4.
