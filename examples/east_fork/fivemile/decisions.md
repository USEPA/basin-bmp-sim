# Does targeting improve a mixed Fivemile program?

Start with the [four-program comparison](../monitoring/readme.md).
The two optional studies below use the same
[309 crop units](pilot/land.md) and annual model. Either
study runs on its own from the repository root in a fresh output directory.

## Compare programs

```bash
basin-bmp-run examples/east_fork/fivemile/study_decisions.yaml outputs/east_fork/fivemile_decisions
basin-bmp-report outputs/east_fork/fivemile_decisions
```

The [five-program study](study_decisions.yaml) runs only the two prior-use
mixes and the three matched-area arms. Read the remaining arms from
the corresponding studies below. All three use the same original orders
within each selection rule, subject to eligibility.

| Arms | Source for the original draw |
|---|---|
| Two prior-use mixes and three matched-area programs | The five-program study above |
| Three unrestricted mixes | [Targeting](study_targeting.yaml), block 1 |
| Nine unrestricted single practices | [Susceptibility study](../science/decisions/study_susceptible.yaml), block 1. The three uniform arms also appear under `all_crops` in monitoring. |

When using the susceptibility block, compute the two nutrient indicators
directly from its records. Its own `all_targets` **also includes sediment**.
Match on the first block, inventory, parameter set, repeat, evaluation
seed and baseline mass. Different programs generally have different
physical inventories. Keep the two original inventory IDs within a program.
The [enrollment test](../tests/test_enrollment.py) verifies the design of
all 17 arms. To report the first block after running either replicated
study, use `basin-bmp-report <output>/replications/1` with that study’s output
directory from the [catalog](../studies.csv).

## Choose the comparison

| Question | Programs to compare | What stays fixed? |
|---|---|---|
| How far does the budget go? | Within each of `uniform`, `area` and `drainage`, compare `*_budget_329`, `*_budget_340`, `*_budget_590` and `*_budget_mix`. | Field order within each draw and a separate $87,990 cap per program |
| Does targeting help? | Compare the three `*_budget_mix` programs. | One [assigned practice](../data/fivemile/readme.md) per field and the public cap |
| What if some fields already use the practice? | Compare `uniform_budget_mix` with `uniform_prior_mix_1` and `uniform_prior_mix_2`. | Public cap, uniform selection and baseline loads on all 309 fields |
| Which practice works best on the same land? | Compare the three `uniform_matched_*` programs separately. | The same fields within each draw, up to 1,400 acres |

Uniform selection gives each remaining field the same chance. Area weighting
favors larger fields. Drainage weighting splits the weight equally between
each field's share of crop area and its share of mapped tile overlap.
The [payment rates](../equal_budget/readme.md) determine how many whole
fields fit before the first unaffordable offer ends enrollment.

The [evaluation](evaluation_decisions.yaml) crosses two field inventories,
two persistent load maps, two response profiles and two conditional repeats.
That gives 16 evaluations per program and 80 in the five-program study. The [formulation](../equal_budget/formulation.yaml)
includes spatially grouped loads, uncertain flow paths and partial exposure
of shallow phosphorus to nutrient management. Failure probability varies
from 5% to 25%. Reusing the other twelve arms avoids repeating 192 evaluations.

## Read the tradeoffs

In each source’s `report/decision_report.json`, find the program under `strategies`.
The table combines the three sources on a common nutrient-only definition. Spending is the
mean public payment across two plans. Avoided mass is the negative of
`metrics` → `TN_export` or `TP_export` → `1` → `change` → `mean` in kg/yr.

| Program | Spending | TN avoided | TP avoided | Both targets | Both within budget |
|---|---:|---:|---:|---:|---:|
| Uniform no-till (329) | $87,218 | 2,526 | 352 | 16/16 | 16/16 |
| Uniform cover crops (340) | $87,473 | 5,351 | 123 | 11/16 | 11/16 |
| Uniform nutrient management (590) | $87,031 | 11,868 | 384 | 16/16 | 16/16 |
| Uniform mix | $86,865 | 6,542 | 256 | 16/16 | 16/16 |
| Area-weighted mix | $87,647 | 5,395 | 211 | 16/16 | 16/16 |
| Drainage-weighted mix | $86,662 | 5,833 | 226 | 16/16 | 16/16 |
| Uniform mix, prior use 1 | $86,503 | 6,731 | 227 | 16/16 | 16/16 |
| Uniform mix, prior use 2 | $87,083 | 6,289 | 182 | 16/16 | 16/16 |
| Matched no-till | $24,187 | 736 | 89 | 0/16 | 0/16 |
| Matched cover crops | $87,833 | 5,391 | 123 | 11/16 | 8/16 |
| Matched nutrient management | $33,609 | 4,402 | 132 | 11/16 | 11/16 |

- **Check both targets in the same evaluation.** In the five-program and targeting reports,
  `all_targets` requires at least 2,000 kg TN and 100 kg TP avoided per
  year. These thresholds are illustrative. Suspended solids remain a
  continuous outcome. Shared draws limit what 16 successes can tell us.
- **Check actual payments.** The matched programs use each practice's
  rate times 1,400 acres. They enroll 46 fields (1,329.49 acres) and
  41 fields (1,335.75 acres). The second cover crop plan costs $88,039.07.
  The report keeps those fields and tests the $87,990 cap separately in
  `joint_budget_all_targets`. Mean spending alone hides the overrun.
- **Check the spread.** See `evaluated_implementation` for counts and costs,
  `decisions.cost_effectiveness` for payments per kg of positive TP benefit
  where configured and `report/figures/plot_index.json` for the available figures.

## Does the ordering persist?

```bash
basin-bmp-run examples/east_fork/fivemile/study_targeting.yaml outputs/east_fork/fivemile_targeting
basin-bmp-report outputs/east_fork/fivemile_targeting
basin-bmp-report outputs/east_fork/fivemile_targeting/replications/1
```

This [study](study_targeting.yaml) repeats only the three mixed targeting
rules in four [independent blocks](../../../docs/independent_replications.md)
of 48 evaluations. The rules share draws within a block. The assigned
practice on each field stays fixed throughout. Block 1 supplies the
mixed comparison above. Count those 48 results once.

In `report/replication_estimates.csv`, select `TP_export`, location `1`,
quantity `change`, left `uniform_budget_mix` and right `drainage_budget_mix`.
Left minus right change gives the additional mass avoided by drainage
weighting. Positive values favor drainage weighting.

The four differences were **−29.85, +16.46, +33.85 and −22.45 kg TP/yr**.
Their mean was −0.50 kg/yr with a Monte Carlo standard error of 15.31 kg/yr.
The apparent advantage of uniform offers in the first block reversed in
two others. Four blocks leave the ranking unresolved.

## Does the offer score predict treatable risk?

Drainage weights change the chance of enrollment. All 309 units in the
reference share the same marginal rate curves, pathway means and unit
delivery. The 1 km grouping creates correlation without a systematic
advantage per hectare. To isolate targeting from the practice mix, hold
the BMP fixed at 590 and compare the original two funded inventories
per rule, each with the same $87,990 payment cap.

Use each unit’s [mapped overlap](pilot/land.md) as a score d between
zero and one. Its mean across all 3,635.75 ha is D = 0.109866. Test three
associations with the fraction of shallow TP susceptible to 590,
`s = 0.5 + b × (d − D)`. For b = −0.5, 0 or +0.5, all fractions stay
within [0, 1] and the area-weighted mean across the full crop population
remains 0.5. These deliberately broad slopes are sensitivity settings.
No data establish which sign applies.

| Offer rule | Treated ha | Overlap ha | Negative | Zero | Positive |
|---|---:|---:|---:|---:|---:|
| Uniform | 1,396.52 | 137.78 | 347.32 | 346.42 | 345.51 |
| Area | 1,396.56 | 167.59 | 345.61 | 346.42 | 347.24 |
| Drainage | 1,401.39 | 198.75 | 345.04 | 347.62 | 350.21 |

The last three columns give expected kg TP avoided per year conditional
on the funded land. Sum `1.3 × 0.8875 × area × (0.165 + 0.10 × s)` across
enrolled fields, then average the two plans. The zero column checks the
[homogeneous reference](deep.md). Drainage weighting can outperform or
underperform uniform offers depending on the association. A spatial
study needs a selection map formed before enrollment and independent
data on treatable losses for evaluation. Check ditch connections, soils,
legacy P and actual prior use. Reserve entire fields or site-years when
estimating and testing risk. Selecting and scoring fields with the same
realized load would overstate the value of targeting.

## Does the assignment of practices matter?

As a separate check, start from the first block of the mixed study.
Cycle the candidate practice on every field from 329 to 340 to 590 and
back to 329. Repeat once more. Each assignment keeps 103 offers per code.
Regenerate the two funded plans per rule at the same public cap after
each rotation. Use the reference expected reduction per treated hectare
of `1.3 × 0.8875` times 0.136, 0.175 or 0.215, respectively.

| Expected kg TP avoided per year | Original assignment | One rotation | Two rotations |
|---|---:|---:|---:|
| Uniform | 217.83 | 167.99 | 205.39 |
| Area | 196.40 | 175.79 | 221.20 |
| Drainage | 210.57 | 159.37 | 212.31 |

The preferred queue changes when the assignment changes. Count these
as scenarios, with no probability attached. Both tables are analytical
expectations on native plans, distinct from the four sampled block
differences above. The [crop tests](../tests/test_crops.py) regenerate
the plans, apply the eligibility changes before selection and check both
tables. The calculations assume independent scientific factors and
one practice per enrolled unit.

## Where do the results apply?

Outlet `1` sums modeled crop exports with unit delivery. The
[monitoring comparison](../monitoring/readme.md) shows how targeting
changes the benefit within a smaller group of fields. Predicting loads
at monitoring sites requires verified station locations, contributing
areas and routing. For a separate illustration, the existing
[seven-parcel wetland study](../science/wetland/readme.md) places treatment
between two reporting points. Under variable contact, mean TN change is
zero upstream and −168.78 kg/yr downstream. Those points share sources.
Keep their results separate from each other and from the crop comparison.

For more detail, [EF-08](factorial/readme.md) isolates interactions among
uncertainties and [EF-10](attainment/readme.md) examines joint attainment.
