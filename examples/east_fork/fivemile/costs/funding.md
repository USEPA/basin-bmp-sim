# What changes when the payment per acre changes?

The Fivemile example separates the price of keeping an existing treatment
from the amount of land a program can enroll. The two questions have
different answers even when the program has the same $87,990 to spend.

Start with the [framework funding comparison](../../science/economics.md)
with no experiment flag. It uses county fields as the fixed reference.
For nutrient management alone, use the [590 price experiment](nutrient_prices.md).
For three targeting rules and prior-use exclusions, use the
[24-program comparison](programs.md).

To reprice only the fields already selected by the
[fixed budget study](../../equal_budget/readme.md), use the saved study directory.
This skips both enrollment and annual evaluation.

```bash
python -m examples.east_fork.tools.prices outputs/repriced --fixed-study outputs/fivemile_budget
```

## Prepare the funding comparison

After installing the package, run this command from the repository
root with a fresh experiment directory.

```bash
python -m examples.east_fork.tools.prices outputs/funding/inputs --plans-only
```

Inspect `outputs/funding/inputs/plans/accounting.csv` for the two payment
accounts before any annual runs. To evaluate the six schedules, follow the
[batch instructions](../../research/workflows.md) using `outputs/funding` as the root.
Run every row of `inputs/studies.tsv` and create the indicated budget
reports, then collect and verify the results.

```bash
python -m examples.east_fork.tools.ledgers outputs/funding
python -m examples.east_fork.tools.ledgers outputs/funding --verify
```

This comparison uses the county reference, six uniform-offer programs
and all four [scientific cases](decisions.md#what-changes-across-the-four-cases).
It requires 4,608 annual evaluations.

## Read the results

Compare `report/fixed_treatment.csv` and `report/reenrollment.csv`.
Filter to one offer rule, constraint and practice. For example, select
`uniform`, `budget`, `340` and compare `county_standard` with `county_hu`.

- **Same treatment** (`same_treatment`) keeps the original ordered
  placements, design quantities, connections and annual results. The
  reported overrun is the extra funding needed for that exact plan.
  The source inventory keeps its original booked amount and stop reason.
- **Re-enroll** (`reenroll`) uses the framework to draw whole eligible
  fields until the next one would exceed the cap. Unspent dollars remain
  in that program. No later field can jump ahead. Under `matched`, the
  independent area limit still applies. Budget balances are blank for
  these area-constrained rows.

The [FY2025 Ohio price table and source pages](../../practices/costs.md)
document the three field practices. All cases except the coverage target
use a separate $87,990 public cap for each budget program.

| Price case | What changes |
|---|---|
| `statewide_standard` | Ohio statewide payments of $17.31, $62.85 and $24.05/ac for 329, 340 and 590. |
| `county_standard` | Brown and Clermont standard payments of $18.15, $65.91 and $25.22/ac. |
| `county_hu` | The historically underserved rates of $21.78, $79.09 and $30.27/ac apply to every participant as a sensitivity. |
| `nutrient_369` | Only the 590 payment changes from county standard to $33.14/ac. Implementation costs and response assumptions stay at the synthetic-only reference. |
| `coverage_target` | Each program receives $92,274 at county standard rates, based on 1,400 acres of cover at $65.91/ac. The separate matched acreage limit stays unchanged. |
| `gross_stress` | Gross benchmark rates rise 10% before placement rounding. County standard public payments, placements and reductions stay fixed. |

The 590 sensitivity borrows one public rate from scenario 369 and retains
scenario 370's $32.07/ac gross benchmark. A negative benchmark residual
can result. It provides no estimate of farm profit. The pilot
preparation option `--nutrient-scenario 369` selects that scenario's gross
benchmark too. Net farm expense remains unknown in this comparison.

### Trace a result

1. Match a row from `fixed_treatment.csv` to `reenrollment.csv` using
   `price_case`, `block`, `rule`, `limit`, `cps` and `inventory`. Compare
   the ordered field IDs, acres, stop reason, overrun and unspent funds.
   `booked_usd` records the inventory's original payment. `public_usd`
   applies the selected rate. Public payments and gross costs are rounded
   to cents per field before summing.
2. Check `physical_sha256` for changes to land or ordered placements.
   The full inventory digest also includes the payment. A price change
   alone can change that digest while preserving the physical plan.
3. Find the re-enrolled plan in `annual.csv.gz` using the same six
   identifiers. Select one scientific case and one pollutant, and
   compare like map, response and implementation draws. Read seeds as
   exact integers or text. Count each plan's cost once across all draws.
4. Use `block_means.csv` to check the [cost per kilogram](cost_report.md)
   and `practice_gaps.csv` to compare practices at a common payment.
   The six funding schedules run independently. In the optional
   [expanded comparison](programs.md#shared-annual-results), match
   `evaluated_price_case`, `evaluated_inventory_sha256` and
   `evaluated_public_usd` to the original run. The applied payment
   and inventory in the re-enrollment ledger belong to the new offer.
