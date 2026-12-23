# What can a program buy, and how much export does it avoid?

Raising a public payment can reduce the acreage a Fivemile program
can afford. This workflow compares the cost of retaining the original
fields with the benefits of enrolling again. It pairs the [four scientific
cases](readme.md#four-paired-decision-cases) without assigning probabilities.

For just the nine equal-budget phosphorus comparisons and joint nitrogen
and phosphorus targets, run [EF-10](../fivemile/attainment/readme.md)
directly. It needs no price preparation or ledger commands.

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

The loop runs the studies listed in `inputs/studies.tsv`, stores them in
`runs/` and reports the budget studies. The ledger checks the results
and writes `report/`. Choose one option in the preparation command.

| Option | Comparison | Full annual evaluations |
|---|---|---:|
| No experiment flag | [Six funding cases](../fivemile/costs/funding.md) and six uniform alternatives | 4,608 |
| `--nutrient-prices` | [Six payments for CPS 590](../fivemile/costs/nutrient_prices.md) and six uniform alternatives | 4,608 |
| `--all-programs` | [24 alternatives](../fivemile/costs/programs.md) at three payments for CPS 590 | 3,840 |
| `--all-programs --independent-prices` | Verification with separate runs at every payment | 9,216 |

Add `--reduced` to use a quarter of these model calls. It retains
both blocks, inventories and load maps with one response and replicate
per map. For individual studies see [price preparation](price_inputs.md)
and [decision summaries](decision_metrics.md).

For existing complete runs with budget reports, run only the ledger
commands. Collection requires all four cases and a fresh `report/`.
Add `--holdout costs.csv` when collecting to score independent cost
records. Otherwise validation remains pending.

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

| File in `report/` | Question |
|---|---|
| `fixed_treatment.csv` | What would the original county fields cost at each schedule? Repricing alone can exceed the cap and involves no new model runs. |
| `reenrollment.csv` | Which fields fit at the new payment? Enrollment stops at the first unaffordable field. Check unspent funds and the stopping reason. |
| `cost_effectiveness.csv` | What is mean re-enrolled spending divided by mean signed mass avoided? Adverse outcomes count. Nonpositive or near-zero means leave the ratio blank. |
| `block_means.csv` | Which independent means enter [cost per kilogram](../fivemile/costs/cost_report.md#how-the-estimates-work)? |

Round each placement to cents and count each plan once. Keep public
payments separate from gross resource costs. Actual farm costs are unknown.
The [expanded comparison](../fivemile/costs/programs.md#shared-annual-results)
reuses county outcomes for 21 unchanged programs at each higher price.
`evaluated_price_case` and `evaluated_inventory_sha256` identify the
source run in the annual table. `public_usd` uses the requested schedule.

## Read the uncertainty

The full design uses two independent blocks, each with two inventories,
two maps, two response profiles and two conditional replicates. The
resulting 32 evaluations per program and case give **one degree of
freedom** for the MCSE. The price and pollutant columns add no independent
blocks. Two blocks cannot establish a robust policy ranking.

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
