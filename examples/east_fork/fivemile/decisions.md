# Does targeting improve a mixed Fivemile program?

Start with the [48-evaluation example](readme.md) for a quick comparison
of three practices. The two optional studies below use the same
[309 crop units](../research/pilot/land.md) and annual model. Either
study runs on its own from the repository root in a fresh output directory.

## Compare programs

```bash
basin-bmp-run examples/east_fork/fivemile/study_decisions.yaml outputs/east_fork/fivemile_decisions
basin-bmp-report outputs/east_fork/fivemile_decisions
```

Choose the comparison that answers your question in the [study](study_decisions.yaml).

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
That gives 16 evaluations per program and 272 in total. The [formulation](../equal_budget/formulation.yaml)
includes spatially grouped loads, uncertain flow paths and partial exposure
of shallow phosphorus to nutrient management. Failure probability varies
from 5% to 25%. The first three programs repeat the introductory results.
Count those draws once.

## Read the tradeoffs

In `report/decision_report.json`, find each name under `strategies`.
The table shows selected results with the supplied seeds. Spending is the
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
| Matched cover crops | $87,833 | 5,391 | 123 | 11/16 | 8/16 |

- **Check both targets in the same evaluation.** Under `decisions`,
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
  and `report/figures/plot_index.json` for tradeoffs and conditional results.

## Does the ordering persist?

```bash
basin-bmp-run examples/east_fork/fivemile/study_targeting.yaml outputs/east_fork/fivemile_targeting
basin-bmp-report outputs/east_fork/fivemile_targeting
```

This [study](study_targeting.yaml) repeats only the three mixed targeting
rules in four [independent blocks](../../../docs/independent_replications.md)
of 48 evaluations. The rules share draws within a block. The assigned
practice on each field stays fixed throughout. Block 1 reproduces the
mixed comparison above, so the two studies share 48 results.

In `report/replication_estimates.csv`, select `TP_export`, location `1`,
quantity `change`, left `uniform_budget_mix` and right `drainage_budget_mix`.
Left minus right change gives the additional mass avoided by drainage
weighting. Positive values favor drainage weighting.

The four differences were **−29.85, +16.46, +33.85 and −22.45 kg TP/yr**.
Their mean was −0.50 kg/yr with a Monte Carlo standard error of 15.31 kg/yr.
The apparent advantage of uniform offers in the first block reversed in
two others. Four blocks leave the ranking unresolved.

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
