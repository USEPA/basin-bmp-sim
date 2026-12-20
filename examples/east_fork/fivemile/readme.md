# How much pollution can $87,990 prevent in Fivemile Creek?

The [study](study.yaml) compares three ways to spend the same public
budget on 309 crop units. No-till (329), cover crops (340) and nutrient
management (590) each get a separate $87,990 cap. Each eligible field has
the same chance of being selected next. For each draw the three programs
follow the same field order and stop at the first unaffordable whole field.
Different [payments per acre](../equal_budget/payments.csv) change how
much land each program can treat.

## Run the comparison

After installation, run both commands from the repository root using a
fresh output directory.

```bash
basin-bmp-run examples/east_fork/fivemile/study.yaml outputs/east_fork/fivemile
basin-bmp-report outputs/east_fork/fivemile
```

## Read the results

Open `outputs/east_fork/fivemile/report/decision_report.json`. Under
`strategies`, start with `uniform_budget_329` and compare its results
with `uniform_budget_340` and `uniform_budget_590`.

1. Check `evaluated_implementation` for the field count, spending and
   reason enrollment stopped.
2. Follow `metrics` → `TP_export` → `1` → `change` → `mean`. A change of
   −100 means 100 kg less phosphorus exported per year. Read nitrogen
   (`TN_export`) and suspended solids (`TSS_export`) the same way.
3. Open `report/figures/plot_index.json` in the output directory to
   find the phosphorus distributions and variance breakdowns.

The [evaluation](../equal_budget/evaluation.yaml) crosses two field
inventories per practice with two load maps, two response profiles and
two conditional replicates. These 48 evaluations illustrate uncertainty
in export from the modeled crop area with unit delivery. The shared draws
limit precision for close rankings.

## Explore a follow-up question

To compare single practices with a mixed program, try the
[17-program comparison](decisions.md). A second, optional run checks
whether the apparent benefit of targeting persists across independent draws.

- How does targeting change enrollment? Try the [nine budget programs](../equal_budget/readme.md).
- Where do benefits occur? Compare [nested crop groups and Fivemile monitoring records](../monitoring/readme.md).
- What changes on identical land or after excluding prior users? See [enrollment](../equal_budget/enrollment.md).
- Which assumptions affect rankings? Compare the [paired cases](../science/readme.md) or [eight uncertainty combinations](factorial/readme.md).
- How often does one plan meet both nutrient targets? See [joint attainment](attainment/readme.md).
- How does the model generate plans and paired responses? See the [pilot design](pilot/readme.md).
- What does an avoided kilogram cost? Compare [payment schedules](costs/funding.md), [offer rules](costs/programs.md) and [cost effectiveness](costs/cost_report.md).

The [recorded field orders](field_orders.csv) let the [enrollment test](../tests/test_land.py)
check how statewide and county payment rates change the acreage that fits
under a fixed cap. The study generates its own field orders.

Compare [historical obligations per acre](../empirical/fivemile/readme.md) or [weaker shallow phosphorus removal](../empirical/response/paired_checks.md) against the original runs.
