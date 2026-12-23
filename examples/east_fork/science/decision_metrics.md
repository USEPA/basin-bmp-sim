# How often does a program meet its target?

In these [four studies](readme.md), **joint** in `block_metrics.csv` means meeting one
pollutant target and the public cap in the same annual evaluation.
The illustrative crop-source targets are 2,000 kg total nitrogen (TN),
100 kg total phosphorus (TP) or 40,000 kg suspended solids avoided per year.

From the repository root, save each budget study under its case name.

```bash
basin-bmp-run examples/east_fork/science/decisions/study_stochastic.yaml outputs/budget/stochastic
basin-bmp-report outputs/budget/stochastic
python -m examples.east_fork.tools.decisions outputs/metrics_one --budget outputs/budget --cases stochastic
```

To include all 24 programs, complete the remaining budget studies and the
[matched and prior-use extension](readme.md#extend-the-four-cases-to-all-24-alternatives).
Supply one set of runs per price. For example, the following command
combines the four budget studies with the 16 inventory-specific studies.

```bash
python -m examples.east_fork.tools.decisions outputs/metrics --budget outputs/budget --enrollment outputs/fivemile_inputs/runs
```

Use `--budget-usd` for a different public cap. It must match the amount
used to generate each capped inventory. Changing this analysis option alone
cannot re-enroll fields. Use a fresh output directory each time.

## Check both nutrient targets

To test TN **and** TP together, use [EF-10](../fivemile/attainment/readme.md).
It compares three nutrient management payments per offer rule. It checks
both individual outcomes and means over repeats of each plan, map and
response profile.

## Read the decision tables

| Output | What to look for |
|---|---|
| `block_metrics.csv` | One row per case, independent block, strategy and pollutant. Compare the target, affordable and joint fractions within the same row. |
| `estimates.csv` | One mean and Monte Carlo standard error (MCSE) per program or paired contrast. A blank right-hand strategy identifies a single program. |
| `<case>.json` | Framework replication estimates including baseline, scenario, change, per-block means and sample standard deviations in their original sign convention. |

With all four cases and the enrollment studies, the command also writes
`scores.csv` for practice rankings, ties and regret, `pairs.csv` for
practice contrasts, and `precision.csv` for changes in each contrast
between consecutive cases. In `variance_shares.csv` each component's
mean variance across blocks is divided by the sum of those means. A zero
total leaves the shares undefined. The 24-program analysis includes
`enrollment.csv` for targeting rules and prior-use exclusions. Trace
each observation through `evaluations.csv` using the block, inventory,
parameter set, replicate, pollutant and run manifest hash.

For `estimates.csv`, avoided mass equals baseline minus scenario.
**Positive favors the left practice.** A TP difference of −5 kg/yr
for 329 minus 590 means nutrient management (590) avoided 5 kg/yr
more than no-till (329). Native JSON and parent reports use change
(scenario minus baseline), reversing this sign while preserving MCSE.
Inspect both block differences. Two blocks give only one degree of freedom.

## What enters each statistic

- The reader verifies original IDs, shared draws and fixed treatment across
  cases using saved records, manifests and inventories. No model rerun occurs.
- Thresholds include equality. Matched acreage has no public cap, so
  affordability and joint fractions are blank. Count each inventory's
  payment once even though it appears for each pollutant.
- Pool both inventories before partitioning variance. Averaging separate
  reports would lose between-inventory variation. The eight components
  sum to each block's population variance in squared kg/yr.
- The [replication analysis](../../../docs/independent_replications.md)
  estimates MCSE across independent block means or paired block differences.
  One block leaves MCSE blank. Additional maps, responses, prices and
  pollutants add no independent blocks.
