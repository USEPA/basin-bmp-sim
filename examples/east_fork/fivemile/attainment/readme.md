# EF-10 · Can the same plan meet both nutrient targets?

A single evaluation can miss a target that a plan meets on average.
The three Fivemile studies measure both outcomes for the same fields and
scientific assumptions. They also compare the phosphorus benefit of
nutrient management with no-till at three payment rates.

## Run the studies

Use the installed framework from the repository root. Each study is
independent of the other output directories. Start with uniform offers
in a fresh directory. These commands work in PowerShell and Bash.

```bash
basin-bmp-run examples/east_fork/fivemile/attainment/study_uniform.yaml outputs/east_fork/attainment_uniform
basin-bmp-report outputs/east_fork/attainment_uniform
basin-bmp-report outputs/east_fork/attainment_uniform/replications/1
```

The first report gives paired means and errors across eight blocks.
The last command gives the first block's decision tables and plots.
Use the following commands **instead of the example above** for all
three studies and their block reports. Choose fresh output paths if
the example has already run.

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
and [offer rules](../../research/demonstration/programs.md). Each alternative
enrolls whole fields in order until the next field would exceed its
own $87,990 cap. The analysis budget checks the actual amount paid.

| Strategy suffix | Practice | Public payment per acre |
|---|---|---:|
| 329 | No-till | $18.15 |
| 340 | Cover crops | $65.91 |
| 590_2522 | Nutrient management | $25.22 |
| 590_2864 | Same treatment, different payment | $28.64 |
| 590_3314 | Same treatment, different payment | $33.14 |

The alternative [payments](../../science/price_inputs.md) change enrollment. They
keep the 590 treatment and response assumptions fixed. No-till and cover
crops have one rate each, so each needs only one run per rule and block.
Compare payments using the same offer order. Always keep the rules separate.

The [evaluation](evaluation.yaml) reuses the [clustered-load formulation](../../equal_budget/formulation.yaml)
with variable susceptibility of shallow TP to nutrient management.
All quantities refer to annual crop-source export at location 1 with
unit delivery. They do not establish a watershed allocation, an observed
baseline or reliability across weather years.

## Two ways to count success

Use the [illustrative targets](../../evidence/readme.md) of at least
2,000 kg TN and 100 kg TP avoided per year. TSS remains a continuous
output. Only TN and TP enter the joint test. The framework uses change
equal to scenario minus baseline, so the limits in YAML are negative
and the comparisons are inclusive.

Each strategy has one new inventory per independent block. Two maps
cross two shared response profiles, including the failure probability.
Each of the four parameter sets gets four conditional placement outcomes.
That gives 16 evaluations per block, 128 per strategy, 640 per rule
and 1,920 overall. Within a rule and block, all five alternatives
share physical and scientific seed schedules. Different rules may
select different fields with the same seed.

In each block open `report/decision_report.json` and select a strategy
by name. The report contains the following inputs.

| Question | Where to look | Denominator per block |
|---|---|---:|
| Do both targets hold in the same individual evaluation? | `decisions.all_targets` | 16 evaluations |
| Are the two targets met and the complete plan affordable? | `decisions.joint_budget_all_targets` | 16 evaluations |
| Does one nutrient meet its target? | `decisions.targets` under the corresponding nutrient | 16 evaluations |
| What is the mean TN change on this particular plan, map and response profile? | `uncertainty_metrics.TN_export.1.change.by_parameter_set` under each set's `mean` | 4 repetitions per set |

For **estimated long-term attainment**, pair that TN mean with the TP
mean for the same block, strategy and parameter set. Negate each mean
to obtain avoided mass. Count one hit when both means meet their targets.
Average those four indicators per block. For the [nine target pairs](thresholds.csv)
repeat the same comparisons at 50%, 100% and 150% of each reference.
These pairs were set before the run. The standard report supplies the
means and the per-evaluation counts. The test on means and the grid
are separate calculations. The CSVs record the review criteria.
To recompute per-evaluation counts for another threshold pair, copy
the block's `analysis.yaml` to a scratch directory, set each
`results_dir` to the absolute path of its completed run, adjust
the two signed thresholds and run [basin-bmp-analyze](../../../../docs/ensemble_analysis.md#analyze-completed-runs)
on the copy with a new report path. Leave the original configuration
and its output directory intact.

For example, if B2 and C2 hold mean TN and TP **changes** and F2 and G2
hold positive targets, use `=--AND(-B2>=$F$2,-C2>=$G$2)`. A cell
alternating between reductions of (2,200, 90) and (1,800, 110) misses
the joint target on every evaluation but meets it at the mean. Multiplying
the two marginal hit rates would also give a different answer.

Keep **one inventory per block**. The framework's parameter-set summary
averages across all selected inventories. Increasing the inventory count
would mix distinct plans before thresholding. Increase the independent
block count to sample more plans. Four repetitions give a noisy estimate
of expected performance, particularly close to a target. Check sensitivity
to more repetitions before using a threshold for a decision.

## Precision and paired comparisons

Under each parent `report/replication_estimates.csv`, select
`TP_export`, location `1`, quantity `change`, left suffix `329` and
one of the three right suffixes beginning with `590_`. The framework
subtracts right change from left change. A positive result means more
avoided TP for 590. Use the paired MCSE on that row. The block reports
also give the nondominated strategies for mean cost and mean TN and TP
change within that block.

For joint attainment, use the eight block fractions as the independent
observations. For differences, subtract within each block first. The
Monte Carlo standard error (MCSE) equals the sample standard deviation
divided by the square root of eight. Replicate draws, pollutant rows and
prices add no independent observations. Constant block fractions cannot
establish precision near zero or one.

The [precision checks](precision.csv) use an illustrative 10 kg TP/yr
difference (10% of the reference TP target) and numerical goals of
2.5 kg TP/yr for the gap and 0.02 for fractions. These are planning
assumptions. A small MCSE does not establish materiality or local validity.
The eight fresh blocks use new physical, response and map seeds. Keep
them separate from the [earlier payment studies](../../science/economics.md) and
the saved-offer experiment. See [independent replications](../../../../docs/independent_replications.md)
for adding blocks and [precision planning](../../research/demonstration/cost_precision.md)
for estimating the cost of a separate run.

## Reproduce the default checks

At the reference targets, uniform no-till meets both limits in 93 of
128 evaluations (72.66%). Averaging first gives 24 of 32 plan and
parameter combinations (75.00%, MCSE 9.45 percentage points). Of the
32 combinations, 28 meet TN and 28 meet TP. The paired joint count
tracks which combinations meet both. Tightening the pair to 3,000 kg
TN and 150 kg TP leaves 15 of 32. For all strategies together, the
first two replicates and the last two give different joint decisions
in 11 of the 480 combinations at the reference targets.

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
