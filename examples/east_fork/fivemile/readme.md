# How much pollution can $87,990 prevent in Fivemile Creek?

Start with the [four programs and the map](../monitoring/readme.md). The
first three compare no-till (329), cover crops (340) and nutrient management
(590) across 309 modeled crop units. The fourth restricts cover crop offers
to the provisional lower monitoring group. Each program has its own
$87,990 public payment cap. The modeled outcome is annual export from
cropland, with unit delivery.

The first three programs share uniform offer orders within each draw.
Enrollment stops before the first unaffordable whole field.
[Per-acre payments](../equal_budget/payments.csv) determine the land treated.
A lower payment can reach more land even when its benefit per hectare is lower.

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

Use [study.yaml](study.yaml) only for a regression or a saved empirical
comparison at location `1`. For the three unrestricted programs its
48 evaluations already appear at `all_crops` in the monitoring run.
The [equivalence test](../tests/test_delivery.py) matches inventory hashes,
seeds, all three baseline masses, scenarios and changes. The two reports
have **different target definitions**. The [control](../equal_budget/evaluation.yaml)
requires 2,000 kg TN, 100 kg TP **and** 40,000 kg suspended solids avoided
annually. Monitoring requires the two nutrients and reports solids separately.
Use fresh output directories from the repository root.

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
