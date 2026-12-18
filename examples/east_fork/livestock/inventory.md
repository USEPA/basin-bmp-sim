# Can a missing herd change the decision?

**AFO-5 · Inventory sensitivity.** In this example the original BMPs
avoid the same 43.08 kg of phosphorus per year whether or not a third
herd appears in the source inventory. The fraction of phosphorus avoided
falls from 68.5% to 40.4% when the inventory includes 28 additional cattle.
The extra load also changes how often the plan meets both nutrient limits.

The [coverage study](treatment.md) keeps three operations in every load
calculation and changes who gets treatment. Here we first hold treatment
fixed and change the assumed size of the extra source. All sites are
synthetic. These runs require no survey data or previous study outputs.

## Run the comparison

From the repository root after installation, use fresh output directories.
The [analysis](inventory_analysis.yaml) reads the directories listed below.

```bash
basin-bmp-run examples/east_fork/livestock/study_inventory_omitted.yaml outputs/east_fork/livestock_inventory_omitted
basin-bmp-run examples/east_fork/livestock/study_inventory_small.yaml outputs/east_fork/livestock_inventory_small
basin-bmp-run examples/east_fork/livestock/study_inventory_large.yaml outputs/east_fork/livestock_inventory_large
basin-bmp-analyze examples/east_fork/livestock/inventory_analysis.yaml outputs/east_fork/inventory/decision_report.json
basin-bmp-plot outputs/east_fork/inventory/decision_report.json outputs/east_fork/inventory/figures --metric TP_export --location total --kind distribution
```

## How much load remains?

The original [combined plan](../data/livestock/combined.yaml) treats two
facilities and three fields. The [expanded plan](../data/livestock/all_sites.yaml)
adds waste storage at the third facility and nutrient management on parcel 6.
Compare the three original-plan rows first. Within either populated case,
compare the two plans to see the added benefit of expanding treatment.

| Extra cattle | Treatment plan | TN remaining (kg/yr) | TP remaining (kg/yr) | TP avoided | Both limits met |
|---|---|---:|---:|---:|---:|
| [Omitted](study_inventory_omitted.yaml) | Original | 87.37 | 19.81 | 68.5% | 14/16 |
| [15](study_inventory_small.yaml) | Original | 202.48 | 46.38 | 48.2% | 1/16 |
| 15 | Expanded | 129.52 | 29.26 | 67.3% | 10/16 |
| [28](study_inventory_large.yaml) | Original | 281.62 | 63.43 | 40.4% | 0/16 |
| 28 | Expanded | 166.01 | 36.18 | 66.0% | 6/16 |

Read `outputs/east_fork/inventory/decision_report.json` under `strategies`.

- For each nutrient, follow `metrics` → `TN_export` or `TP_export` → `total`.
  Remaining load is `scenario.mean`. The percentage above is
  `−100 × change.mean / baseline.mean`, a ratio of means.
- `decisions.all_targets.attained` counts draws with at most 140 kg TN
  **and** 35 kg TP remaining per year. These teaching limits approximate
  half the [fixed untreated loads](treatment.md). They have no regulatory basis.
- The four parameter sets share assumptions across four repeats each.
  The 16 observations per row show how the method works. Avoid interpreting
  the counts as precise success probabilities or inferring equal costs.

## What happens on the additional receiving field?

The [reporting layer](../data/livestock/inventory/reporting.gpkg) includes
all five teaching parcels in `total`. Its second location, `field_6`, counts
only direct runoff and manure-derived field export on parcel 6. It is
already included in `total`. The point geometries serve only as map labels.
Neither location represents a monitoring station.

For example, examine the 15-head case after running the commands above.

```bash
basin-bmp-report --diagnostics outputs/east_fork/livestock_inventory_small
```

In that study's own `report/decision_report.json`, the two targets now
check for **no local increase** in TN or TP at `field_6`. The original
plan passes in 9 of 16 draws. The expanded plan passes in all 16. In the
other seven original-plan draws, operation 2 sends manure to parcel 6.
Increased collection at its facility shifts some loss to that field even
as total export falls. Check `afo_manure_assignments`, `afo_load_components`
and `afo_operation_budgets` via `report/diagnostics/index.json`.

## Where do the inputs come from?

[USDA NASS, 2022 Census of Agriculture, Ohio County Table 11, PDF page 15](https://www.nass.usda.gov/Publications/AgCensus/2022/Full_Report/Volume_1%2C_Chapter_2_County_Level/Ohio/st39_2_011_011.pdf#page=15)
reports Clinton County cattle on feed. In the 1–19 class, 104 head on
seven farms gives 15 after rounding the class mean. The 20–49 class has
85 head on three farms, giving 28. These are two example sizes. The census
does not identify missing farms in East Fork, their operating periods or
their manure handling. The cases have no probability weights.

- [Omitted](../data/livestock/inventory/omitted.gpkg) sets the extra head
  count to zero. Retaining its 0.05 ha footprint keeps receiving area and
  assignments identical. Removing parcel 6 would also erase other manure
  delivered there. The exercise isolates missing animals on a fixed map.
- [Small](../data/livestock/inventory/small.gpkg) and
  [large](../data/livestock/inventory/large.gpkg) change only that count
  relative to the omission control. The extra herd uses illustrative
  ranges of 180–365 occupied days, 288–432 kg per animal (±20% around
  the [360 kg reference](../statistical/stochastic/excretion_factors.csv)),
  65–85% nitrogen retention and 90–100% phosphorus retention during handling.
- All cases use the [coverage assumptions](../data/livestock/readme.md#treatment-coverage-and-uncertainty)
  for the original operations, collection, field export and BMP response.
  The same draws keep production per animal matched across the two
  nonzero sizes. [Source tests](../tests/test_sources.py) check the
  placements, seeds, assignments and mass balances behind the comparisons.
