# East Fork livestock experiments

The December 2026 inventory identifies livestock activities in five East
Fork subwatersheds. It tells us **which animal classes and places to examine**.
The East Fork PLET workbook supplies regional reference counts and weather.
Local occupancy, housing, manure destinations and current practices remain
uncertain. All results are conditional annual source exports.

## Choose a question

Each study runs independently with the installed annual model. Use the
[default](../studies.csv) or [research](../research/studies.csv) catalog
for the output directory. All seven use detailed retention.

| Study | Question | Annual evaluations |
|---|---|---:|
| [L1. Full collection](study_baseline.yaml) | If all managed manure is collected, how much export remains on receiving land and how does nutrient management change it? | 32 |
| [L2. Treatment](study_treatment.yaml) | With potential lot exposure, what changes under storage, nutrient management or both? | 64 |
| [L3. Recovery](study_recovery.yaml) | Can collecting more manure increase losses from receiving land? | 32 |
| [L4. Targeting](study_targeting.yaml) | What if both practices reach just one subwatershed? | 48 |
| [L5. Pasture](study_pasture.yaml) | How do prescribed grazing and exclusion fencing compare on screened pasture? | 4 |
| [L6. Coverage](study_coverage.yaml) | What if the treatment program misses one region while its animals remain in the inventory? | 64 |
| [L7. Inventory](study_inventory.yaml) | How much does omitting a regional source change the apparent effectiveness of that same plan? | 32 |

From the repository root, run L1 in a new directory.

```bash
basin-bmp-run examples/east_fork/livestock/study_baseline.yaml outputs/east_fork/livestock_baseline
basin-bmp-report --diagnostics outputs/east_fork/livestock_baseline
```

In `report/decision_report.json`, read `TP_export` at `receivers`.
The mean annual surface export is **139.39 kg P** under `current` and
**91.69 kg P** under `fields`. Full collection eliminates direct release
by construction. Some manure leaves the accounting area and some nutrients
are lost in handling before land application. The two strategies share
the same starting conditions. The word `current` means no added BMP.

For the other studies, see [treatment and recovery](treatment.md),
[pasture management](../data/livestock/pasture/readme.md) and
[coverage and missing sources](inventory.md). The [results table](results.csv)
reports the seeded means for all seven studies.

## How the 11 records inform the experiments

The [record crosswalk](../data/livestock/inventory.csv) preserves the
original order and identifies the verification step for each record.

| Subwatershed | Records | Reported activity | Representation |
|---|---:|---|---|
| Headwaters, 050902021002 | 1 | Hogs | Regional swine stock. Test collection separately from treatment. |
| Cloverlick, 050902021202 | 5 | Cattle, mixed livestock, two poultry reports and a dairy or miniature goat lead | Use the cattle and chicken reference stocks once each. Withhold the unresolved dairy species and any unverified additional cohorts. |
| Backbone, 050902021204 | 1 | Horses | Test managed horse time and offsite transfers. |
| Poplar, 050902021201 | 1 | Mixed pasture including sheep | Screen mapped pasture for grazing and fencing. |
| Fivemile, 050902021102 | 2 | Rotational grazing and livestock support with pasture animals | Screen pasture for exclusion fencing. Give no new credit for reported rotation. |
| Unlocated | 1 | Cattle | Keep unassigned. L7 quantifies a known omission without inventing its location or size. |

Ten points fell inside the watershed. Three intersected the existing
2,563-parcel layer, one within a metre of its edge. None intersected the
309 Fivemile crop units. The seven points outside the parcel layer remain
at their reported locations in the private inventory. No point was snapped
to a modeled farm or receiving field. Only aggregated information is
distributed here.

A shared HUC12 cannot establish drainage to a particular stream station.
The supplied PO4 and catalog P04 labels require reconciliation. The two
CLC positions differ by about 0.8 km. A possible Trimble Run and Light Run
split also remains unresolved. See the [station crosswalk](../data/monitoring/readme.md)
and [field verification guide](../empirical/livestock/readme.md).

## What the numbers mean

The [input guide](../data/livestock/readme.md) separates local evidence from
assumptions. The manure studies use a separate zero-background budget and
unit delivery. Compare programs within a study and use the paired comparisons
described in each guide. The pasture study uses total field background
including nonanimal sources. Its polygons already contribute to the
watershed analysis. **Do not add these studies to each other or to the
watershed totals.** The scenarios cannot establish individual farm loads or observed stream delivery.
