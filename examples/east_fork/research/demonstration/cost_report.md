# What does a kilogram of avoided export cost?

Use the [framework comparison](../../science/economics.md) with
`--all-programs` to ask how much public
funding each practice uses, how much the work would cost at FY 2025
gross benchmark rates and how much annual mass it avoids at the crop
source. Results cover no-till (329), cover crops (340) and nutrient
management (590). Compare one pollutant at a time. The same spending
can affect all three pollutants.

Follow the [price and ledger instructions](../workflows.md) to create
`report/cost_effectiveness.csv` and `report/practice_gaps.csv`.
The companion files `fixed_treatment.csv` and `reenrollment.csv` keep
the two accounts separate. Use the [archive check](archive_check.md)
to verify the original nine TP differences and 864 public ratios.

## Reanalyze a completed program review

Choose a fresh directory outside the archived source. From the repository
root with the package installed, run

```bash
python -m examples.east_fork.tools.archive cost-summary archives/programs outputs/costs
python -m examples.east_fork.tools.archive cost-check outputs/costs --kind report
```

Supply a completed historical [program review](programs.md) or the
extracted Cost 06a tables folder containing `rates.json`, `SHA256SUMS.txt`
and `review/`. For the Cost 06b results archive use its `source/`
subdirectory. This command reads existing annual evaluations and keeps
the source's field selection. Historical offer orders can produce different
rankings from fresh framework draws. A plans-only run or precision summary
by itself lacks the required outcomes.

The former interactive `index.html` and `report.pdf` are archived
presentations. Retain those files when checking the original report.
For fresh analyses filter the tables by pollutant, scientific case, offer
rule, constraint and nutrient payment. The [precision analysis](cost_precision.md)
describes the direction check and how to choose a fresh simulation size.

## Read the two cost measures

| Amount | Interpretation |
|---|---|
| Public payment | Actual simulated payment booked under the selected schedule. Only this account draws on the public cap. Each program has its own cap. |
| Gross resource benchmark | Cost of the enrolled design at the statewide unit benchmark. Public assistance is a transfer and stays separate. |
| Benchmark residual | Gross less public. A payment can exceed the benchmark in a payment sensitivity. A negative residual alone tells us nothing about realized farm profit. |
| Net farm cost | Blank. We would need changes in operations, revenue, avoided expenses and assistance in comparable dollars. |

The [pricing guide](../../practices/costs.md) lists units, designs and source
pages. The payment sensitivities keep synthetic-only management and its
$32.07/ac resource rate. The [2026 service quotes](../../practices/field_costs.md)
have a different year and narrower scope. The [structural examples](../../practices/structural_costs.md)
need separate project and lifetime accounts. Neither enters these ratios.

The ledger keeps fixed treatment and re-enrollment separate. Fixed
overrun is the extra money needed to keep the original fields after
repricing. All cost-per-kg estimates use re-enrolled plans. A blank
dollar balance indicates matched acreage. Prior-use exclusions apply
only to 329 and 340. An outcome reused at a different price takes its
payment from the new ledger entry.

## How the estimates work

1. Within each block, average spending over inventories once per program.
   Average the signed reductions over the full balanced grid of draws.
   Keep adverse outcomes, including when an unchanged treatment is
   evaluated once and reused under several price schedules.
2. For each cost basis divide the mean of the block costs by the mean
   of the block reductions. This gives dollars per kg for one crop
   year. An average of individual cost ratios would let tiny reductions
   dominate and would discard failed treatments with zero reductions.
3. Flag negative and near-zero reductions and report their shares of
   draws. Suppress the ratio if the mean is adverse or within 1e-9 kg/yr
   of zero. A positive mean within two Monte Carlo standard errors (MCSE)
   of zero is flagged `uncertain`. Treat such ratios as unstable. A single
   block can give a point estimate but cannot estimate MCSE.
4. Let C and Y denote block cost and avoided mass, and R the ratio of
   their sample means. For each block compute `(C - R * Y) / mean(Y)`.
   The sample standard deviation of these terms divided by the square
   root of the number of independent blocks is the first-order MCSE of
   R. For a difference of ratios, first subtract the terms for the two
   programs in the same block. This retains covariance within and across
   programs. Approximation quality degrades near a zero denominator.

In **practice_gaps.csv** each comparison is left minus right. Positive
mass favors the left practice. Negative dollars per kg means the left
practice costs less per kg. The dollar differences compare two average
ratios. They do not divide an incremental expense by an incremental mass.
The direction field applies to mass alone. A small MCSE cannot validate
a price, select a scientific case or establish a farm's willingness to
participate.

In **cost_effectiveness.csv**, `forgone_kg_yr` is the largest sample
mean among the eligible practices less this practice's mean, within
the same price, rule, constraint, scientific case and pollutant.
`mean_regret_kg_yr` instead averages the gap to the leader in each draw.
That second comparison assumes perfect hindsight. Both omit a no-action
option. A relative leader can still increase export.

## Check the evidence

The example ships without local holdout observations. The report marks
validation as pending and writes a header-only **validation.csv**. A
model run, a payment schedule or a multi-year aggregate obligation
cannot serve as a held-out invoice. Start with deidentified 590 records.
Separate designs, tiers, price years and costs covered. Record original
quantities, units, sources and dollar conversions alongside the analysis.

To evaluate an external prediction, copy **holdout_template.csv**
outside the report. Freeze predictions before examining the observed
costs. Exclude every record of each held-out farm, year or project from
calibration. Aggregate repeated lines for that group within each scope.

| Columns | What to provide |
|---|---|
| `evaluation_id`, `holdout_unit`, `holdout_id`, `held_out` | Unique row ID, one of `farm`, `year`, `project`, anonymous group ID (four digits for a year), and `true` to attest that the whole group was held out. |
| `cps`, `price_year`, `scope` | 329, 340, 590, 412 or 656, common dollar year, and a consistent description of design, work covered, quantity basis and prediction method. |
| `evidence`, `cost_basis` | Use `obligation` with `public`, or `bid` or `invoice` with `gross`. Compare the same work and payment stage. |
| `predicted_usd`, `observed_usd` | Nonnegative comparable totals in the common price year. Enter an explicit zero only for a known zero. |
| `nominal_coverage`, `lower_usd`, `upper_usd` | Optional predictive interval. Enter a probability between zero and one and both bounds, or leave all three blank. Use one probability per comparison group. |

```bash
python -m examples.east_fork.tools.archive cost-summary archives/programs outputs/scored --holdout observations.csv
```

For a fresh experiment, pass `--holdout observations.csv` to the
`ledgers` command when first collecting its report.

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

For the reanalysis command, **schedules.json** retains the selected rates and sources.
**plan_accounts.csv** includes ordered fields, payment, residual, stopping
reason and physical hashes for both experiments. The source workflow
rounds charges to cents per placement. The report checks account identities
in cents. For multiple fields it checks rate times aggregate area within
half a cent per field because the exported accounts lack each placement's
quantity. **block_means.csv** retains the independent means used in the
ratios. **manifest.json** records the source digest, design, scripts,
versions and output hashes. Keep the source review for exact draw IDs.
Verification checks saved outputs and example inputs. External validity
requires independent observations.
