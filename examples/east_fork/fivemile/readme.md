# How much pollution can $87,990 prevent in Fivemile Creek?

Start with the [monitoring comparison](../monitoring/readme.md). No-till
(329), cover crops (340) and nutrient management (590) share a random
offer order across 309 crop units. A fourth program limits cover crops
to 75 units. Each has its own $87,990 public payment cap and stops before
the first unaffordable whole field. [Payments per acre](../equal_budget/payments.csv)
therefore affect both area and annual pollution avoided.

At the reference rates, nutrient management avoided 384 kg of phosphorus
per year on average, compared with 352 kg for no-till. These are modeled
crop exports with no transport losses. The ranking depends on how much
deep phosphorus each practice can affect.

## Choose a follow-up

| Question | Where to look |
|---|---|
| Does the advantage of 590 depend on which phosphorus can respond? | [Deep phosphorus and the paired eight-block check](deep.md) |
| Could a drainage map improve targeting? | [Offer order, treatable risk and practice mix](decisions.md) |
| What changes on the same fields or after prior use? | [Matched area and eligibility](../equal_budget/enrollment.md) |
| How often does one plan meet both nutrient targets? | [Conditional means and individual outcomes](attainment/readme.md) |
| How much variation arises under equal expected effects? | [Factorial check](factorial/readme.md) and [pilot precision](pilot/precision.md) |
| What does an avoided kilogram cost? | [Payments](costs/funding.md), [offer rules](costs/programs.md) and [cost effectiveness](costs/cost_report.md) |

## Reproduce the single-outlet control

The three unrestricted programs already supply all 48 control evaluations
at `all_crops`. Run [study.yaml](study.yaml) from the repository root
only to reproduce location `1` or verify the [match](../tests/test_delivery.py)
in inventories, seeds, baselines and outcomes.

**The reports count success differently.** Monitoring requires annual
reductions of 2,000 kg nitrogen and 100 kg phosphorus. The
[control](../equal_budget/evaluation.yaml) also requires 40,000 kg less
suspended solids. Use a fresh destination.

```bash
basin-bmp-run examples/east_fork/fivemile/study.yaml outputs/east_fork/fivemile
basin-bmp-report outputs/east_fork/fivemile
```

Read `metrics → TP_export → 1 → change → mean` in `report/decision_report.json`.
A change of −100 means 100 kg less phosphorus exported per year.
The [historical obligation](../empirical/fivemile/readme.md) and
[shallow response](../empirical/response/paired_checks.md) checks
preserve the single-outlet convention. The [recorded offer orders](field_orders.csv)
support the separate [analytical price screen](costs/nutrient_prices.md).
The annual model generates its plans from the inputs and seeds.
