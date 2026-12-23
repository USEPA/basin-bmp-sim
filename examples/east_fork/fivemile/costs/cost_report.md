# What does a kilogram of avoided export cost?

Divide mean spending by mean annual mass avoided at the Fivemile crop
source. Keep all outcomes, including those where exports rise.
The same dollar can affect three pollutants. Report each separately.

Run the [framework comparison](../../science/economics.md) with
`--all-programs` using the [ledger instructions](../../research/workflows.md).
In `report/cost_effectiveness.csv` filter by pollutant, scientific case,
offer rule, constraint and price. Compare no-till (329), cover crops
(340) and nutrient management (590) in `report/practice_gaps.csv`.
Check [simulation precision](cost_precision.md) before ranking them.

## Read the two cost measures

| Amount | Interpretation |
|---|---|
| Public payment | Simulated payment at the selected rate. Only this account draws on the public cap. Each program has its own cap. |
| Gross resource benchmark | Cost of the enrolled design at FY 2025 statewide rates. Public assistance is a transfer and stays separate. |
| Benchmark residual | Gross less public. A payment can exceed the benchmark in a payment sensitivity. A negative residual alone tells us nothing about realized farm profit. |
| Net farm cost | Blank. We would need changes in operations, revenue, avoided expenses and assistance in comparable dollars. |

The [pricing guide](../../practices/costs.md) lists units, designs and source
pages. The payment sensitivities keep synthetic-only management and its
$32.07/ac resource rate. The [2026 service quotes](../../practices/field_costs.md)
have a different year and narrower scope. The [structural examples](../../practices/structural_costs.md)
need separate project and lifetime accounts. Neither enters these ratios.

Only `reenrollment.csv` supplies plan costs for these ratios.
`fixed_treatment.csv` instead shows the extra funding to retain the
original fields. A blank budget balance means matched acreage.
Prior-use exclusions apply only to 329 and 340.

## How the estimates work

1. Average spending once per inventory within each block. Average signed
   reductions over all draws. Divide mean block cost by mean block
   reduction for one crop year. Averaging individual ratios would
   overweight tiny benefits and discard zero outcomes.
2. Report adverse and near-zero shares. Suppress ratios at mean reductions
   ≤ 10⁻⁹ kg/yr. A positive mean within two Monte Carlo standard errors
   (MCSE) of zero is flagged `uncertain`. One block cannot estimate MCSE.
3. For block cost C, avoided mass Y and ratio R of their sample means,
   compute `(C − R × Y) / mean(Y)` per block. Divide the sample standard
   deviation by the square root of the block count for the first-order
   MCSE of R. For ratio differences, subtract the terms within each block
   first to preserve covariance. The approximation weakens near zero.

In `practice_gaps.csv`, positive avoided mass favors the left practice.
Negative USD/kg means it costs less per kg. Subtract the two average
ratios directly. The direction check applies only to mass.

In `cost_effectiveness.csv`, `forgone_kg_yr` measures the shortfall from
the best mean within the selected alternatives. `mean_regret_kg_yr`
averages the shortfall from each draw's leader, assuming perfect hindsight.
Both omit inaction, so even the leader can increase export.

## Check the evidence

Local validation is pending. The supplied runs produce a header-only
`validation.csv`. Start with deidentified 590 observations. Match the
design, payment tier, price year and scope. Document unit and currency
conversions. A pooled obligation cannot validate an individual invoice.

Copy `holdout_template.csv` outside the report. Withhold entire farms,
years or projects from calibration. Freeze predictions before reviewing
observations and aggregate repeated charges within each group and scope.

| Columns | What to provide |
|---|---|
| `evaluation_id`, `holdout_unit`, `holdout_id`, `held_out` | Unique row ID, one of `farm`, `year`, `project`, anonymous group ID (four digits for a year), and `true` to attest that the whole group was held out. |
| `cps`, `price_year`, `scope` | 329, 340, 590, 412 or 656, common dollar year, and a consistent description of design, work covered, quantity basis and prediction method. |
| `evidence`, `cost_basis` | Use `obligation` with `public`, or `bid` or `invoice` with `gross`. Compare the same work and payment stage. |
| `predicted_usd`, `observed_usd` | Nonnegative comparable totals in the common price year. Enter an explicit zero only for a known zero. |
| `nominal_coverage`, `lower_usd`, `upper_usd` | Optional predictive interval. Enter a probability between zero and one and both bounds, or leave all three blank. Use one probability per comparison group. |

For a [24-program comparison](programs.md), include the holdout file
when first collecting the report. Choose a fresh experiment directory
if you already have a report.

```bash
python -m examples.east_fork.tools.ledgers outputs/programs --holdout observations.csv
python -m examples.east_fork.tools.ledgers outputs/programs --verify
```

Validation groups rows by holdout unit, practice, price year, evidence,
cost basis and scope. The report gives sample counts, predicted and
observed totals, total bias, median signed error and median absolute
error. Errors are predicted minus observed. Coverage counts observations
inside either boundary or between them, using only rows with intervals.
The code checks the attestation and group IDs. The study author must
verify independence and comparability against the original records.
The report saves aggregate scores and a digest of the supplied file.
Review small groups and scope labels for confidentiality before sharing.

## Audit trail

Keep the experiment's `inputs/`, `runs/` and `report/` folders together.
In `report/`, `schedules.json` retains the rates, `annual.csv.gz` identifies
the underlying model runs and `block_means.csv` retains the independent
means used in the ratios. The [two ledgers](funding.md#trace-a-result)
record the ordered fields, payment, residual, stopping reason and physical
hash for every plan. In the report manifest, `evaluations` counts
schedule-specific entries, `native_evaluations` counts model calls and
`reused_evaluations` counts the repeated entries. Each evaluation includes
all three pollutants. The manifest also records source and output digests,
validation status and package versions. Use
`--verify` to check the saved report, prepared inputs and underlying runs.
