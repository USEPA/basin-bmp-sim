# What changes when several fields share a contractor quote?

Hiring a drill and a separate spray pass costs **$32.20/ac** under both
quoting arrangements. On 46 fields the standard deviation of the average
charge rises from **$1.47 to $7.88/ac** when one quote per service covers
the whole job. The 2026 Ohio charges exclude seed and product. Actual
farm records are needed to price the complete change.

## Run the comparison

Use inventory 1 for the three uniform [budget programs](../equal_budget/study.yaml)
($87,990 each) and [matched programs](../equal_budget/study_enrollment_1.yaml)
(1,400 acres each). The framework uses FY 2025 county payments. The
second command verifies the schedule and saved tables.

```bash
python -m examples.east_fork.tools.field_costs outputs/services --draws 8192
python -m examples.east_fork.tools.field_costs outputs/services --verify
```

To price the six uniform alternatives in every block and inventory of
a [completed funding comparison](../research/workflows.md#reprice-treatments-and-enroll-new-plans),
supply the directory containing `inputs/`, `runs/` and `report/manifest.json`.

```bash
python -m examples.east_fork.tools.field_costs outputs/service_review --from-review outputs/fivemile_prices --draws 8192
```

The [field budget tool](../tools/field_costs.py) checks the county ledger
against saved inventories. Each plan is identical across scientific cases
and counts once. `plans.csv` lists hashes, ordered fields, acres and FY 2025
payments and gross costs. `settings.json` marks plans as `generated` for
previews or `retained` for completed runs. The 2026 quotes leave enrollment
and pollutant response unchanged.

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

Copy [farm_2026.json](farm_2026.json) outside the example. Use nominal
2026 amounts, `null` for unknowns and zero for confirmed absence of change.
One profile applies to every selected acre. Run distinct farm conditions
separately. The management choices carry no probabilities.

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

Default runs assign one job per service per field or one job per service
across all fields. For actual jobs, filter `jobs.csv` to one grouping and
keep only `service,pid,job_id`. Supply anonymous job IDs with one row per
selected service and field. Rerun with `--jobs my_jobs.csv`.

One service and job share a price across all relevant fields and plans
in each draw. A repeated job adds no independent observations. Only quotes
depend on the price seed. At per-acre SD d, variance in total charges for
one service is d² times the sum of squared job acreages. Sum across
services under the assumed independence. This excludes uncertainty in
survey means, farm conditions and enrollment.
