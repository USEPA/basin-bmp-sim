# Does targeting improve a mixed Fivemile program?

Drainage weighting beat uniform offers in two of four blocks. The mean
difference was **−0.50 kg phosphorus avoided per year** with a Monte Carlo
standard error of 15.31 kg/yr. The ranking remains unresolved.

Start with [four programs](../monitoring/readme.md). These extensions
use the same [309 units](pilot/land.md) and annual model. Run each from
the repository root in a fresh directory.

## Compare programs

```bash
basin-bmp-run examples/east_fork/fivemile/study_decisions.yaml outputs/east_fork/fivemile_decisions
basin-bmp-report outputs/east_fork/fivemile_decisions
```

The [study](study_decisions.yaml) runs five programs. Reusing the other
12 saves 192 evaluations. Combine the following sources for all 17.

| Arms | Source for the original draw |
|---|---|
| Two prior-use mixes and three matched-area programs | The five-program study above |
| Three unrestricted mixes | [Targeting](study_targeting.yaml), block 1 |
| Nine unrestricted single practices | [Susceptibility study](../science/decisions/study_susceptible.yaml), block 1. The three uniform arms also appear under `all_crops` in monitoring. |

For each replicated study run `basin-bmp-report <output>/replications/1`
using the [catalog](../studies.csv) output. Recompute joint nutrient hits
for the susceptibility records because `all_targets` also requires sediment.
Match block, inventory ID, parameter set, repeat, evaluation seed and
baseline. Retain both inventory IDs per program even when programs select
different land. See the [enrollment test](../tests/test_enrollment.py).

## Choose the comparison

| Question | Programs to compare | What stays fixed? |
|---|---|---|
| How far does the budget go? | Within each of `uniform`, `area` and `drainage`, compare `*_budget_329`, `*_budget_340`, `*_budget_590` and `*_budget_mix`. | Field order within each draw and a separate $87,990 cap per program |
| Does targeting help? | Compare the three `*_budget_mix` programs. | One [assigned practice](../data/fivemile/readme.md) per field and the public cap |
| What if some fields already use the practice? | Compare `uniform_budget_mix` with `uniform_prior_mix_1` and `uniform_prior_mix_2`. | Public cap, uniform selection and baseline loads on all 309 fields |
| Which practice works best on the same land? | Compare the three `uniform_matched_*` programs separately. | The same fields within each draw, up to 1,400 acres |

Uniform offers give each remaining field equal weight. Area favors
larger fields. Drainage averages each field’s shares of crop area and
mapped tile overlap. [Payments](../equal_budget/readme.md) determine how
many fields fit before the first unaffordable offer.

The [evaluation](evaluation_decisions.yaml) crosses two inventories,
two load maps, two response profiles and two placement repeats. That gives
16 evaluations per program and 80 here. The [model](../equal_budget/formulation.yaml)
groups loads spatially, varies nutrient pathways and limits shallow
phosphorus exposure to 590. Failure probability ranges from 5% to 25%.

## Read the tradeoffs

Find `strategies` in each `report/decision_report.json`. The selected rows
below show mean public payments for two plans and annual nutrient reductions
in kg/yr. Negate `metrics` → `TN_export` or `TP_export` → `1` → `change`
→ `mean` to read avoided mass.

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

- **Both targets** require 2,000 kg nitrogen and 100 kg phosphorus avoided
  in the same evaluation. The five-program and targeting reports use
  this definition for `all_targets`. Shared draws limit inference.
- **Both within budget** also requires payments within $87,990
  (`joint_budget_all_targets`). The matched programs use practice-specific
  caps for 1,400 acres. They enroll 46 fields (1,329.49 acres) and 41 fields
  (1,335.75 acres). The second cover crop plan costs $88,039.07. It fails
  the budget test despite the affordable mean.
- Find counts and payments in `evaluated_implementation`, payments per
  positive kg of TP avoided in `decisions.cost_effectiveness` where configured
  and plots in `report/figures/plot_index.json`.

## Does the ordering persist?

```bash
basin-bmp-run examples/east_fork/fivemile/study_targeting.yaml outputs/east_fork/fivemile_targeting
basin-bmp-report outputs/east_fork/fivemile_targeting
basin-bmp-report outputs/east_fork/fivemile_targeting/replications/1
```

The [targeting study](study_targeting.yaml) runs three mixed programs in
four [independent blocks](../../../docs/independent_replications.md) of
48 evaluations. Practices stay assigned to the same fields. Rules share
draws within each block. Block 1 supplies the comparison above.

In `report/replication_estimates.csv`, select `TP_export`, location `1`,
quantity `change`, left `uniform_budget_mix` and right `drainage_budget_mix`.
Left minus right change measures the extra mass avoided by drainage
weighting. The gaps were **−29.85, +16.46, +33.85 and −22.45 kg TP/yr**.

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

Outlet `1` sums annual crop exports without transport losses.
[Monitoring](../monitoring/readme.md) shows how smaller groups benefit.
Station loads need verified sites, contributing areas and routing.
The separate [wetland example](../science/wetland/readme.md) illustrates
upstream and downstream reporting. Keep overlapping totals separate.

See [EF-08](factorial/readme.md) for changes in spread and ranking and
[EF-10](attainment/readme.md) for joint target attainment.
