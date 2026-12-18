# What changes when several fields share a contractor quote?

A hired drill and a separate spray pass together average **$32.20/ac**
in the 2026 Ohio survey. A contractor who quotes one rate for the whole
job exposes every acre to that rate. With many independent quotes, high
and low prices can partly offset one another. This example estimates how
that choice affects the subtotal for the selected fields. Seed, product
and farm records are still needed to price the full change.

## Run the comparison

Use a fresh directory for each run. The first command runs the framework
inventory generator for the three uniform [budget programs](../equal_budget/study.yaml)
and the three uniform [matched programs](../equal_budget/study_enrollment_1.yaml).
It uses inventory 1, the FY 2025 county standard payments, $87,990 per
budget program and 1,400 acres per matched program. The second command
checks the input schedule and hashes of the saved tables.

```bash
python -m examples.east_fork.tools.field_costs outputs/services --draws 8192
python -m examples.east_fork.tools.field_costs outputs/services --verify
```

To price the six uniform alternatives in every block and inventory of
a [completed funding comparison](../research/workflows.md), supply the
directory containing `inputs/`, `runs/` and `report/`.

```bash
python -m examples.east_fork.tools.field_costs outputs/service_review --from-review outputs/fivemile_prices --draws 8192
```

The [field budget tool](../tools/field_costs.py) verifies the
completed studies and joins the county enrollment ledger to the actual
inventories. It reads a single scientific case because each plan is
identical across the four cases. Each inventory counts once.

For a [historical decision review](../research/demonstration/decisions.md), give
`--from-review` the directory with the original manifest and block
directories. A table-only summary lacks the booked inventories.
The example keeps the exact booked fields and prices, even
when the historical payment schedule was statewide. No offers are redrawn.
To compare new county enrollments, use the funding comparison above.

`plans.csv` records the inventory hash, FY 2025 public and gross dollars,
treated acres and ordered field IDs. All 2026 alternatives use these
same plans. No service draw changes enrollment or pollutant response.
`settings.json` records the original payment schedule. It distinguishes
the fresh preview (`generated`), a price comparison (`retained`), a
framework decision run (`decision_review`) and earlier offers (`historical`).

### Example for the first budget inventory

With the distributed seed 12701, the first cover crop program selects
46 fields covering 1,329.49 acres. For `dedicated_spray`, the lognormal service
subtotal per enrolled acre has the following distribution using quote
seed 901 and 8,192 draws. These are conditional price percentiles.

| Quoting arrangement | Expected USD/ac | Analytical SD | Simulated P05 | Simulated P95 |
|---|---:|---:|---:|---:|
| Separate quote per field for each service | 32.20 | 1.47 | 29.89 | 34.64 |
| One quote per service across all fields | 32.20 | 7.88 | 21.32 | 46.27 |

Filter `summary.csv` to block 1, inventory 1, budget, 340, dedicated
spray and lognormal. Read the four columns ending in `_usd_ac` to
reproduce this table. Field area is the cropped part of a mapped unit. A unit
identifier alone gives no information about actual contractor jobs.

## Read the cost accounts

- `components.csv` lists signed expected changes per acre for each
  mutually exclusive management case. A blank price is unknown.
- `summary.csv` gives the expected subtotal of priced items, analytical
  SD, simulated mean, sample SD and percentiles in **2026 dollars per
  plan** for one crop year. Columns ending in `_usd_ac` give the
  corresponding per-acre figures. Compare each family with its own
  `expected_subtotal_usd`. The fixed case uses the arithmetic means.
  `unpriced` lists missing operating components. With no priced items,
  the subtotal stays blank. A plan with no acreage incurs no operating cost.
- `mean_operating_change_usd` requires every operating component.
  `mean_net_farm_usd` also requires a 2026 margin loss and payment.
  The net change equals operating change plus lost margin less payment.
  A negative result represents savings. The distributed scenario leaves
  farm totals blank. Keep the [FY 2025 benchmarks and payments](costs.md)
  separate from this calculation.
- `fields.csv` and `jobs.csv` record the contributing acres and service
  assignments. `settings.json` includes fitted rates, service seed, draw
  count, enrollment prices and source reference. `farm.json` records the
  farm assumptions. `manifest.json` lists input and output hashes.

## Supply farm information

Copy [farm_2026.json](farm_2026.json) outside the example and edit the
copy. Use nominal 2026 amounts and the same units throughout. Leave
unsupported inputs at `null`. Use zero for a documented absence of
change. The profile represents one set of assumptions applied to every
selected acre, so use separate runs for distinct farm conditions. Select
the management case matching the actual baseline. No probabilities are
assigned to alternative management choices.

```bash
python -m examples.east_fork.tools.field_costs outputs/farm_check --farm my_farm.json
```

The [annual calculations](../tools/field_costs.py)
use straight-line allocations for one-time outlays. Benefiting acres and
years describe the farm that incurred each cost. They can differ from
the acres in the simulated program. All per-acre changes use the sign
of new expense minus old expense. Enter avoided owned costs and received
payments as positive amounts. Use a negative margin loss for a gain and
exclude expenses already itemized.

**329, no-till.** Divide conversion outlays by benefiting acres and
years. Add planting and unshared herbicide changes. Subtract one hired
chisel pass only if it would otherwise occur. The owned alternative
deducts only avoidable operating expenses such as fuel, labor and wear.
The no-displacement case deducts neither. Allocate any shared cover
termination to 340 once. The three practice programs are alternatives.

**340, drilled cover.** Multiply pure live pounds per acre by the
delivered bulk price per pound and divide by the lot's pure-live fraction.
The template sets 50 lb/ac as a scenario within the 40–60 lb/ac range in
[Ohio guidance for drilled rye after corn, p. 1](https://www.midwestcovercrops.org/wp-content/uploads/2020/01/MCCC-116-OH-post-corn.pdf#page=1).
Vary the rate in the copy to compare assumptions. Charge the drill once.
An unchanged spring pass and mix add zero. A changed mix adds the
product difference alone. A dedicated pass adds the spray service and
its incremental product.

**590, synthetic nutrients.** Allocate the initial plan over its
participating acres and years, add annual records, and multiply the
signed fertilizer quantity change by the price per pound on the same
basis. Compare unchanged testing with an additional grid test every three
or four years, following [Tri-State recommendations, pp. 13–14](https://marion.osu.edu/sites/marion/files/imce/2020%20TRI-STATE%20FERTILIZER%20-%20Adobe%20File.pdf#page=14).
With only ten quotes, hold the event at $8.55/ac. The annual allocations
are $2.85 and $2.1375/ac respectively. Cash expense falls in the test
year. Confirm lab coverage and use zero increment for equivalent baseline
testing. For application, choose unchanged, replacement or one additional
variable-rate pass. Replacement uses matched new minus old quotes if
both are supplied. Otherwise the $10.96 minus $9.68 survey difference is
a fixed sensitivity. The two unpaired survey rows cannot identify the
variance of that difference.

## Price distributions and job IDs

[Ohio State University Extension, Ohio Farm Custom Rates 2026](https://bpb-us-w2.wpmucdn.com/u.osu.edu/dist/9/29991/files/2026/06/Ohio-Farm-Custom-Rate-Summary-2026-June-29.pdf)
reports service charges on pages 3, 4 and 9. See the [six survey rows](service_rates.csv)
and [sampling code](../tools/field_costs.py).
For arithmetic mean m and standard deviation d in USD/ac, lognormal
log-variance is ln(1 + d²/m²) and log-mean is ln(m) less half that
variance. The gamma alternative uses shape (m/d)² and scale d²/m.
Each positive distribution matches the same two moments. Survey extremes
are observations. These fits cannot validate local tails.

The two default cases assign each service either one job per field or
one job for all fields. For known jobs, filter `jobs.csv` to one grouping,
drop the grouping column, and replace the IDs with anonymous job labels.
Keep exactly one row per selected `service,pid` pair, in columns
`service,pid,job_id`. Run the same source with `--jobs my_jobs.csv` to
use those assignments. Each service, job and draw shares a price across
all relevant fields and alternatives. The price seed affects only quotes.
Repeated appearances of one job across plans or blocks provide no extra
independent price observations.

Different services draw independently as a sensitivity assumption. For
a given service with per-acre SD d, the variance of total charges is d²
times the sum of squared job acreages. Sum these variances for independent
services. The annual results hold other components fixed and exclude
uncertainty in the survey means, farm conditions and enrollment.
