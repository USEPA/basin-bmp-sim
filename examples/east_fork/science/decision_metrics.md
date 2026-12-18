# How often does a program meet its target?

Use the [four decision studies](readme.md) to measure target attainment
and compare reductions between practices. Keep each budget study in a
directory named for its scientific case, for example
`outputs/budget/stochastic`. Run this short version from the repository
root after installation.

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

The [EF-10 studies](../fivemile/attainment/readme.md) use the installed commands to
compare three payment rates for nutrient management under each offer rule.
Keep the existing per-evaluation target and cost summaries here. EF-10
also tests TN and TP together after averaging transient outcomes for
each fixed plan, map and response profile.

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

In the CSVs, avoided mass equals baseline minus scenario. For paired rows,
**positive favors the left practice**. The native JSON and parent study
report define change as scenario minus baseline. Their change contrasts
therefore have the opposite sign. The MCSE is identical in either direction.

For example, compare `uniform_budget_329` with `uniform_budget_590` for
TP. An estimate of −5 kg/yr in the paired CSV would mean 590 avoided
5 kg/yr more than 329 on average. Inspect both block differences in the
JSON before interpreting the sign. The two default blocks give one degree
of freedom for precision. The example cannot settle a close ranking.

## What enters each statistic

- The retained study manifests, annual records and physical inventories
  supply the inputs. The reader verifies the original IDs, common
  scientific draws and unchanged treatment within a program across cases.
- Target fractions use each study's inclusive annual thresholds. The
  joint fraction counts outcomes meeting both that pollutant's target
  and the public cap. Matched acreage has no public cap, so affordability
  and joint fractions are blank. For an earlier budget study without an
  analysis threshold, the framework applies its decision summary to the
  retained records with the original enrollment cap.
- The mean payment counts each inventory once. It appears on each
  pollutant row. Funding three pollutants does not triple that cost.
- Each block contains both original inventory IDs. For the enrollment
  extension, the framework's streaming summary consumes each inventory
  with all its observations. This retains between-inventory variation.
  Averaging two single-inventory variance reports would lose that term.
  The eight crossed components sum to population variance on that block's
  grid, in squared kg/yr.
- The [replication analysis](../../../docs/independent_replications.md)
  takes one whole-block mean per strategy. For paired programs it first
  subtracts within each block, then computes the MCSE across independent
  blocks. A single block leaves MCSE blank. Repeated maps, responses,
  prices and pollutants do not increase the independent count.

The summaries are read-only. They use the packaged statistical reports and
aggregators without rerunning the annual model. They do not infer costs
per kilogram or assign probabilities to the four scientific cases.
