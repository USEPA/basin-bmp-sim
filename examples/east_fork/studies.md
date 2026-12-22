# Three BMP comparisons

Run these commands from the repository root after [installation](../../readme.md#install).
Choose a fresh directory for each pair. Open `report/decision_report.json`
under that directory and find the named entry in `strategies`.
All results are long-term annual source exports. A negative `change`
means a reduction. TN, TP and TSS denote total nitrogen, total phosphorus
and total suspended solids.

## Which field plans meet both targets within budget?

```bash
basin-bmp-run examples/east_fork/watershed/study_cultivated.yaml outputs/east_fork/watershed_cultivated
basin-bmp-report outputs/east_fork/watershed_cultivated
```

The [combined study](watershed/uncertainty.md) assigns field practices to
eligible cultivated area. Untreated land continues to supply background
mass. Its 2,563 parent parcels cover 38.03% of East Fork. This study
excludes explicit livestock loading.

Read `decisions.all_targets` for reductions of at least 42,000 kg TN
and 2,500 kg TP in the **same** outcome. Read `decisions.joint_budget_all_targets`
to also require the **complete plan** to fit $600,000 in gross resource
cost. Three plans per program, two load maps, two shared response profiles
and two conditional failure repeats give 24 evaluations per program.

| Program | Mean gross cost | Mean TN avoided, kg/yr | Mean TP avoided, kg/yr | Plans under cap | Both nutrient targets |
|---|---:|---:|---:|---:|---:|
| Mixed, 100 placements | $192,978 | 10,744 | 562 | 3/3 | 0/24 |
| Mixed, 300 placements | $589,181 | 30,747 | 1,410 | 2/3 | 0/24 |
| Cover crops, 300 placements | $1,065,801 | 44,102 | 1,555 | 0/3 | 0/24 |

A mean cost below the cap can hide an unaffordable plan. For
`mixed_300`, the three costs round to $571,212, $604,514 and $591,816.
Each plan contributes eight outcomes. The 16 affordable outcomes represent
two plans. None of the 12 means over conditional repeats meets both
nutrient thresholds. This small grid cannot rule out success on new maps
or with other plans.

The [input construction](data/watershed/readme.md) uses the same expected
per-hectare rates as the Fivemile comparison. Restoring the original
higher means on those same mixed 300 plans produces 13/24 nutrient hits,
including 7/24 within budget. The [paired sensitivity results](watershed/uncertainty.md)
separate this effect from pricing and deep treatment assumptions. Correct treatment
area alone cannot establish local loading or the fraction that reaches
a practice.

## Where does a cover crop budget help most?

```bash
basin-bmp-run examples/east_fork/monitoring/study.yaml outputs/east_fork/monitoring
basin-bmp-report outputs/east_fork/monitoring
```

The [Fivemile comparison](monitoring/readme.md) stops enrollment under a
public payment cap of $87,990. Each of the four programs uses two
inventories, two maps, two response profiles and two failure repeats.
Compare `uniform_budget_340` with `lower_only_340`. Negate
`metrics.TP_export.LOCATION.change.mean` to read the kg TP/yr avoided.

| Reporting area | Uniform | Restricted |
|---|---:|---:|
| `lower` · 75 crop units | 24.70 | 96.92 |
| `all_crops` · 309 crop units | 123.04 | 96.92 |

The lower group is part of the total. Its boundary is provisional.
Restricting offers shifted the benefit into that group. The apparent loss
across all crops depends on the two realized maps, enrolled hectares and
sampled responses. The exercise cannot validate station concentrations.

For `uniform_budget_590`, 16/16 outcomes meet the two crop reduction
targets of 2,000 kg TN and 100 kg TP per year. **0/16** also reduce TSS
by 40,000 kg/yr. To reproduce both definitions on one set of records,
run the following optional check.

```bash
python -m examples.east_fork.tools.comparisons attainment outputs/east_fork/monitoring/runs/uniform_budget_590 --tss 40000
```

Across [eight paired blocks](fivemile/deep.md), the average TP benefit
of nutrient management minus no-till changes from +27.68 to −31.94 kg/yr
when deep TP receives no treatment credit. The contrast is sensitive to
that assumption. Both rankings remain imprecise.

## What changes at each livestock source?

```bash
basin-bmp-run examples/east_fork/livestock/study_treatment.yaml outputs/east_fork/livestock_treatment
basin-bmp-report --diagnostics outputs/east_fork/livestock_treatment
```

Use `metrics.TP_export.total.scenario.mean` for the outcome and
`receivers` and `direct` for the pathway breakdown. Each strategy
holds the same three regional animal sources and assumed management
schedule across four parameter sets and four repeats. These are
[planning scenarios](data/livestock/readme.md). The study assigns no
farm-specific stock or treatment cost.

| L2 strategy | Total TN export, kg/yr | Total TP export, kg/yr | Receiving land TP, kg/yr |
|---|---:|---:|---:|
| Assumed current | 4,979.46 | 947.12 | 77.44 |
| Storage | 2,018.34 | 425.31 | 77.44 |
| Field management | 4,865.08 | 921.55 | 51.87 |
| Both | 1,903.96 | 399.74 | 51.87 |

The livestock targets require no increase in either nutrient on receiving
land. Total benefits may coexist with higher field loss. [Extra recovery](livestock/treatment.md)
raises mean total TP export by 26.29 kg/yr relative to storage alone in
eight paired blocks under the selected management assumptions. That
increment becomes −6.17 kg/yr with high simulation error under the broader
management sensitivity. Both comparisons retain a benefit against the
untreated baseline. The [regional analysis](livestock/inventory.md)
uses the same L2 outputs to explore treatment and inventory gaps.

## Check the outputs

Both `study_manifest.json` and `report/report_manifest.json` should have
`status` equal to `complete`. The livestock report should also contain
`report/diagnostics/index.json`. Check the [catalog](studies.csv) for
the expected counts, report flags and input versions. See [simulation
precision](research/monte_carlo.md) before interpreting target frequencies
and [the research guide](research/readme.md) for alternative inputs.
