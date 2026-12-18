# What can a program buy, and how much export does it avoid?

Use the installed framework to enroll Fivemile fields under different
payments. The packaged statistical annual model evaluates each enrolled
plan. The example then joins the verified annual results to the payment
records. The four [scientific cases](readme.md#four-paired-decision-cases)
share physical draws and have no assigned probabilities.

For a fresh comparison of all nine equal-budget TP gaps and joint TN
and TP attainment, use the [EF-10 studies](../fivemile/attainment/readme.md).
They require no price preparation or ledger commands.

## Run the full comparison

Choose a new output folder. Run the following from the repository root
in Bash after installation. The [PowerShell workflow](../research/workflows.md)
uses the same list of ordinary studies.

```bash
set -e
root=outputs/fivemile_prices
python -m examples.east_fork.tools.prices "$root/inputs" --all-programs
while IFS=$'\t' read -r study output report; do
    basin-bmp-run "$root/inputs/$study" "$root/runs/$output"
    if [ "$report" = 1 ]; then basin-bmp-report "$root/runs/$output"; fi
done < "$root/inputs/studies.tsv"
python -m examples.east_fork.tools.ledgers "$root"
python -m examples.east_fork.tools.ledgers "$root" --verify
```

The preparation command writes inputs in `inputs/`. The loop saves
completed studies under `runs/` and requests standard replication reports
for the budget studies. The ledger command reconciles the results in
`report/`. Start with `report/primary_tp.csv` for the paired phosphorus
comparison. To change the experiment, replace `--all-programs` in the
preparation command with one of the options below.

| Option | Comparison | Full annual evaluations |
|---|---|---:|
| No experiment flag | [Six funding cases](../research/demonstration/funding.md) and six uniform alternatives | 4,608 |
| `--nutrient-prices` | [Six payments for CPS 590](../research/demonstration/nutrient_prices.md) and six uniform alternatives | 4,608 |
| `--all-programs` | [24 alternatives](../research/demonstration/programs.md) at three payments for CPS 590 | 9,216 |

All modes publish the CSV tables. The expanded mode adds a program
summary and enrollment comparisons. For a shorter check add `--reduced`
to the preparation command. It keeps both blocks, both
inventories per block and both maps, using one response profile and
one replicate per map. It uses a quarter of the evaluations above.

To inspect or run individual YAML files with `basin-bmp-run` and
`basin-bmp-report`, see [price preparation](price_inputs.md). For an
existing complete `inputs/` and `runs/` tree with the parent budget
reports, run just the two ledger commands above. Reconciliation needs all
four scientific cases and a fresh `report/` directory. Use `--holdout costs.csv`
when creating a report to score independent cost records. Without those
observations, validation stays pending. The
[decision summaries](decision_metrics.md) can also read individual cases.

## Follow a phosphorus comparison

1. In `report/primary_tp.csv`, find `county_standard` and `uniform`.
   This row compares nutrient management (590) with no-till (329) at
   $87,990 each under partial shallow TP susceptibility. A positive
   difference means 590 avoids more phosphorus at the crop source.
2. In `runs/county_standard/budget/susceptible/report/replication_estimates.csv`,
   select `TP_export`, location `1`, quantity `change`, left
   `uniform_budget_329` and right `uniform_budget_590`. The native report
   subtracts the changes in export. This gives the same number as
   subtracting the avoided mass of 329 from that of 590. The paired
   Monte Carlo standard error (MCSE) is unchanged.
3. In `report/decisions/county_standard/block_metrics.csv`, inspect both
   blocks for each strategy. Target, affordability, joint success and
   crossed variance come from the package. Matched land has a 1,400-acre
   limit and no dollar limit. Its affordability and joint columns are blank.
4. In `report/annual.csv.gz`, each combination of program, price, case,
   inventory, block, map, response and replicate has one row per pollutant.
   The `run` path is relative to `runs/`. Use the inventory identifier,
   parameter set, replicate and hashes to locate the retained result.
   The baseline less scenario gives the signed annual mass avoided.

## Keep two cost questions separate

- **Keep the same fields.** `fixed_treatment.csv` reprices the original
  county treatment at each schedule. Its booked amount belongs to the
  county run. The new payment can exceed the cap. This ledger requires
  no additional annual model calls.
- **Enroll at the new payment.** `reenrollment.csv` records the actual
  fields, amounts, stopping reason and unused funds from each new study.
  A first unaffordable field ends a budget program. The example evaluates
  every schedule independently, including any change in enrollment.
  An unchanged treatment must reproduce the same annual result under
  identical scientific draws.

Both ledgers count each plan once before response draws. They reconcile
payments rounded at each placement to cents. A different budget or rate
can change acreage without changing treatment response. The gross
resource benchmark and public payment are separate perspectives. Local
farm costs remain unknown without independent cost records.

`cost_effectiveness.csv` divides mean re-enrolled spending by mean
**signed** reduction. Adverse draws stay in the denominator. A zero,
near-zero or negative mean has no reported ratio. This answers a
different question from averaging ratios over beneficial outcomes.
See [cost per kilogram](../research/demonstration/cost_report.md#how-the-estimates-work)
for the paired first-order calculation. `block_means.csv` retains the
independent inputs, and mean regret measures the average shortfall
from the best realized practice on each draw.

## Read the uncertainty

The full design uses two independent blocks, each with two inventories,
two maps, two response profiles and two conditional replicates. The
resulting 32 evaluations per program and case give **one degree of
freedom** for the MCSE. The price and pollutant columns add no independent
blocks. The demonstration cannot establish a robust policy ranking.

- `practice_gaps.csv` reports higher CPS minus lower CPS. The direction
  screen requires a gap greater than two MCSEs in magnitude and the same
  sign after each block omission. It is a descriptive screen.
- The `step_` columns compare the gap with the preceding scientific
  case. A strict reversal crosses zero and excludes ties. The `change_`
  columns compare the gap with the county price under the same science.
- `enrollment_comparisons.csv` compares offer rules or prior-use exclusions
  within one practice. It uses the stated left and right rules.

To estimate the workload for a user-selected precision goal, substitute
the pollutant and desired MCSE in kg/yr below. The example uses 10 kg/yr
only to illustrate the command.

```bash
python -m examples.east_fork.tools.ledgers outputs/fivemile_prices --plan TP 10 > outputs/tp_sizing.csv
```

For paired block standard deviation *s* and goal *e*, the projection
uses the larger of two and the ceiling of (*s* / *e*)² fresh blocks.
The evaluation count covers the pair at the same within-block design.
Zero observed spread gives no projection. A two-block variance estimate
is particularly uncertain. The command runs no simulations and provides
no guarantee of resolving a ranking.

## Compare against saved results

Place the three original [Cost 06 ZIPs](../research/demonstration/archive_check.md)
in `archives/`. Reconstruct the nine original TP gaps and 864 public ratios
from the saved-offer experiment with the following command.

```bash
python -m examples.east_fork.tools.archive cost outputs/check --archives archives
```

Historical offers and newly generated fields can differ.
Report each estimate with its own block count and uncertainty. Never
pool the two experiments.
