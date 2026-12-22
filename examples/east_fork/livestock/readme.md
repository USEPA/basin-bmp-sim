# East Fork livestock experiments

The December 2026 inventory identifies livestock activities in five East
Fork subwatersheds. It tells us **which animal classes and places to examine**.
The East Fork PLET workbook supplies regional reference counts and weather.
Local occupancy, housing, manure destinations and current practices remain
uncertain. All results are conditional annual source exports.

## Start with L2

Run the [treatment study](study_treatment.yaml) in a fresh output folder
from the repository root. It uses 64 evaluations, four strategies with
four response profiles and four repeats per profile.

```bash
basin-bmp-run examples/east_fork/livestock/study_treatment.yaml outputs/east_fork/livestock_treatment
basin-bmp-report --diagnostics outputs/east_fork/livestock_treatment
```

In `report/decision_report.json`, read `metrics.TP_export.total.scenario.mean`.
With half of production collected, storage and receiving-field management
together lower mean TP export from 947.12 to 399.74 kg/yr. Of the 547.38
kg/yr avoided, 521.80 comes from direct runoff control. Preventing runoff
at the Headwaters lot before treatment would greatly reduce that potential.
See the [paired comparisons and annual budgets](treatment.md).

| Question | Where to look |
|---|---|
| What if collection is complete? | [L1](study_baseline.yaml) sets collection to one. Modeled direct runoff drops to zero. The two receiving-field cases average 154.89 and 103.74 kg TP/yr (32 evaluations). |
| What does added collection do? | [L3](study_recovery.yaml) recovers half of the remainder. Compare with storage alone in L2 (32 additional evaluations). |
| What if a program or inventory misses a region? | [Read the L2 regional results](inventory.md). L4, L6 and L7 are derived comparisons. |
| What about grazing and fencing? | [L5](../data/livestock/pasture/readme.md) is a separate field calculation on screened pasture (4 evaluations). |

The [catalog](../studies.csv) identifies the study paths, report flags
and output locations. All four configurations retain detailed records.
The [results](results.csv) give means for every strategy and reporting
group. Positive avoided mass means baseline minus scenario. The
[recovery analysis](treatment.md#what-changes-when-storage-also-collects-more-manure)
uses a different comparator and reports increases in export as positive.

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
| Unlocated | 1 | Cattle | Keep unassigned. L7 omits the Headwaters swine. It gives no estimate for these cattle. |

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
unit delivery. The label `current` means no added practice under the selected assumptions.
Use the paired comparisons
described in each guide. The pasture study uses total field background
including nonanimal sources. Its polygons already contribute to the
watershed analysis. **Do not add these studies to each other or to the
watershed totals.** The scenarios cannot establish individual farm loads or observed stream delivery.
