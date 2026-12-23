# EF-10 · Can the same plan meet both nutrient targets?

Uniform no-till met both targets in **93 of 128 simulations**. Averaging
over placement outcomes first gave **24 of 32** plan and parameter
combinations. These counts answer different questions. The three studies
also test whether paying more per acre for nutrient management changes
its phosphorus advantage over no-till.

## Run the studies

Run uniform offers from the repository root in PowerShell or Bash.
Use fresh output directories.

```bash
basin-bmp-run examples/east_fork/fivemile/attainment/study_uniform.yaml outputs/east_fork/attainment_uniform
basin-bmp-report outputs/east_fork/attainment_uniform
basin-bmp-report outputs/east_fork/attainment_uniform/replications/1
```

The first report compares means across eight independent blocks. The
second shows decisions and plots for block 1. To run all three studies
and individual reports, use **one** loop below in place of the example.

### PowerShell

```powershell
foreach ($rule in "uniform", "area", "drainage") {
    $out = "outputs/east_fork/attainment_$rule"
    basin-bmp-run "examples/east_fork/fivemile/attainment/study_$rule.yaml" $out
    if ($LASTEXITCODE) { throw "Failed study $rule" }
    basin-bmp-report $out
    if ($LASTEXITCODE) { throw "Failed parent report $rule" }
    foreach ($b in 1..8) {
        basin-bmp-report "$out/replications/$b"
        if ($LASTEXITCODE) { throw "Failed block $b for $rule" }
    }
}
```

### Bash

```bash
set -e
for rule in uniform area drainage; do
    out="outputs/east_fork/attainment_$rule"
    basin-bmp-run "examples/east_fork/fivemile/attainment/study_$rule.yaml" "$out"
    basin-bmp-report "$out"
    for b in {1..8}; do
        basin-bmp-report "$out/replications/$b"
    done
done
```

## What the budget buys

The [uniform](study_uniform.yaml), [area](study_area.yaml) and
[drainage](study_drainage.yaml) studies use the same 309 crop units
and [offer rules](../costs/programs.md). Each alternative
enrolls whole fields in order until the next field would exceed its
own $87,990 cap. The analysis budget checks the actual amount paid.

| Strategy suffix | Practice | Public payment per acre |
|---|---|---:|
| 329 | No-till | $18.15 |
| 340 | Cover crops | $65.91 |
| 590_2522 | Nutrient management | $25.22 |
| 590_2864 | Same treatment, different payment | $28.64 |
| 590_3314 | Same treatment, different payment | $33.14 |

[Payment changes](../../science/price_inputs.md) alter 590 enrollment,
holding treatment and response fixed. Compare rates within each offer
rule at the same field order. The [evaluation](evaluation.yaml) uses
[clustered loads](../../equal_budget/formulation.yaml) and partial
shallow phosphorus susceptibility. Location `1` sums annual crop exports
with no transport losses. These are hypothetical scenarios.

## Two ways to count success

The [targets](../../evidence/readme.md) require annual reductions of
at least 2,000 kg nitrogen and 100 kg phosphorus together. Sediment is
reported separately. Signed changes equal scenario minus baseline,
so the YAML uses negative limits and inclusive comparisons.

Each block draws one plan per strategy and crosses two maps with two
response profiles (including failure probability). Four placement repeats
per combination give 16 evaluations per block, 128 per strategy, 640 per
offer rule and 1,920 overall. Within a rule and block all five alternatives
share seeds. Different rules can select different land.

In each block's `report/decision_report.json`, find the strategy by name.

| Question | Where to look | Denominator per block |
|---|---|---:|
| Do both targets hold in the same individual evaluation? | `decisions.all_targets` | 16 evaluations |
| Are the two targets met and the complete plan affordable? | `decisions.joint_budget_all_targets` | 16 evaluations |
| Does one nutrient meet its target? | `decisions.targets` under the corresponding nutrient | 16 evaluations |
| What is the mean TN change on this particular plan, map and response profile? | `uncertainty_metrics.TN_export.1.change.by_parameter_set` under each set's `mean` | 4 repetitions per set |

For **conditional means**, average the four placement outcomes for each
pollutant on the same plan, map and response profile. Negate each mean
to read avoided kg/yr. Count a hit only if both means reach their targets.
For example, alternating reductions of (2,200, 90) and (1,800, 110) miss
the pair every time but meet it at the mean. A spreadsheet formula for
signed changes in B2 and C2 and positive targets in F2 and G2 is
`=--AND(-B2>=$F$2,-C2>=$G$2)`.

To check both counts from block 1, run

```bash
python -m examples.east_fork.tools.comparisons attainment outputs/east_fork/attainment_uniform/replications/1/runs/uniform_329
```

Block 1 gives `hits` = 8 of 16 and `mean_hits` = 2 of 4. Keep one plan per
block because the standard parameter summary averages over inventories.
Increase blocks to sample more plans and repeats to stabilize means near
a threshold. Neither count estimates weather-year success.

Repeat the joint test at the [nine predefined target pairs](thresholds.csv).
For alternative per-evaluation thresholds, copy the block’s `analysis.yaml`
to a scratch directory. Point each `results_dir` at its absolute run path,
edit the two signed limits and run [basin-bmp-analyze](../../../../docs/ensemble_analysis.md#analyze-completed-runs)
on the copy with a new destination.

## Precision and paired comparisons

In each parent `report/replication_estimates.csv`, select `TP_export`
at `1`, quantity `change`, left suffix `329` and a right suffix starting
with `590_`. Left minus right change means **positive favors 590**.
Read the paired Monte Carlo standard error (MCSE) on that row.

For attainment, use one fraction per block. For contrasts subtract
within each block first. Divide the sample standard deviation by √8.
Prices, pollutants and placement repeats add no independent blocks.
Constant fractions cannot establish precision near zero or one.

[Planning assumptions](precision.csv) use a 10 kg TP/yr difference and
MCSE goals of 2.5 kg TP/yr or 0.02 for fractions. Meeting these numerical
goals cannot establish local validity. Keep these blocks separate from
[payment studies](../../science/economics.md) and saved offers. See
[replications](../../../../docs/independent_replications.md) and
[precision planning](../costs/cost_precision.md).

## Reproduce the default checks

Uniform no-till reached both targets in 72.66% of evaluations and
75.00% of conditional means (MCSE 9.45 percentage points). Of the
32 combinations, each nutrient passed in 28 but only 24 passed both.
Raising the targets to 3,000 kg TN and 150 kg TP left 15 joint hits.
Across all strategies, using the first two repeats versus the last two
changed 11 of 480 decisions at the original thresholds.

The table shows avoided TP for 590 minus 329 in kg/yr with the paired
MCSE in parentheses. Each column changes only the payment for 590.

| Offer rule | $25.22/ac | $28.64/ac | $33.14/ac |
|---|---:|---:|---:|
| Uniform | 73.78 (40.55) | 29.31 (34.55) | −25.42 (31.98) |
| Area | 42.21 (36.84) | 2.98 (36.34) | −42.67 (34.11) |
| Drainage | 57.75 (36.76) | 8.62 (32.57) | −39.22 (27.77) |

All nine gaps have MCSE above 2.5 kg TP/yr. None exceeds twice its
MCSE in absolute value. The change of sign across the columns does
not identify a reliable crossover price. At this design the projected
number of fresh blocks for that error goal ranges from 988 to 2,105
using the sample standard deviation of each paired gap. These projections
are sensitive to the eight blocks sampled.

For a separate precision experiment, use a new shared physical seed,
a new evaluation seed and two new crossed map seeds. Change the block
count in each study consistently and use fresh output directories.
Increasing the count alone preserves the initial blocks. Verify the
achieved MCSE on the new sample.
