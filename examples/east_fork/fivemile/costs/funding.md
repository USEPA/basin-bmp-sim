# What changes when the payment per acre changes?

A higher payment can push an existing plan over $87,990. Enrolling
again at that rate can instead shrink the area funded. Fivemile reports
both results for each payment schedule.

Run the [funding comparison](../../science/economics.md) without an
experiment flag for the six schedules below. Use the [590 price test](nutrient_prices.md)
to isolate nutrient management or the [24-program comparison](programs.md)
to vary offer order and prior use.

To reprice only the fields already selected by the
[fixed budget study](../../equal_budget/readme.md), use the saved study directory.
This skips both enrollment and annual evaluation.

```bash
python -m examples.east_fork.tools.prices outputs/repriced --fixed-study outputs/fivemile_budget
```

## Prepare the funding comparison

From the repository root, prepare a fresh directory.

```bash
python -m examples.east_fork.tools.prices outputs/funding/inputs --plans-only
```

Preview both accounts in `outputs/funding/inputs/plans/accounting.csv`.
Follow the [batch instructions](../../research/workflows.md) under
`outputs/funding`. Run all rows of `inputs/studies.tsv` and the indicated
budget reports. Then collect and verify.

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

1. Match the two ledgers on `price_case`, `block`, `rule`, `limit`, `cps`
   and `inventory`. Check field order, acres, stop reason, overrun and
   unspent funds. `booked_usd` retains the original payment. `public_usd`
   uses the selected rate. Round payment and gross cost to cents per field.
2. Compare `physical_sha256` for changes to ordered placements.
   The full inventory hash also includes payment.
3. In `annual.csv.gz`, match those six keys for the re-enrolled fields.
   Select one case and pollutant, align map, response and implementation
   draws and preserve seeds as exact integers or text. Charge each plan once.
4. Use `block_means.csv` for [cost per kilogram](cost_report.md) and
   `practice_gaps.csv` for comparisons at a common price. All six schedules
   use separate runs with paired seeds. In the [expanded comparison](programs.md#shared-annual-results),
   `evaluated_price_case`, `evaluated_inventory_sha256` and
   `evaluated_public_usd` identify the original run behind a new offer.
