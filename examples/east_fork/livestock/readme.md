# East Fork livestock experiments

How much nutrient export comes from lot runoff and from fields
receiving manure? The December 2026 inventory identifies animal classes
and places to examine. The East Fork PLET workbook supplies regional counts and
weather. Housing, occupancy and manure destinations remain unverified.

## Start with L2

The [treatment study](study_treatment.yaml) holds collection at 50% and
compares storage, field nutrient management and both against no added
practice. Each strategy uses four response profiles and four repeats
per profile, for 64 evaluations. Run from the repository root.

```bash
basin-bmp-run examples/east_fork/livestock/study_treatment.yaml outputs/east_fork/livestock_treatment
basin-bmp-report --diagnostics outputs/east_fork/livestock_treatment
```

In `report/decision_report.json`, compare `metrics.TP_export.total.scenario.mean`
for `current` and `combined`. Mean total phosphorus (TP) export falls from
947.12 to 399.74 kg/yr. Lot runoff control accounts for 521.80 of the
547.38 kg/yr avoided. [Check lot exposure](treatment.md#how-much-does-lot-contact-matter)
before applying that result locally.

| Follow-up | What changes | Extra evaluations |
|---|---|---:|
| [L1](study_baseline.yaml) | Full collection eliminates direct runoff. Field management lowers TP export from 154.89 to 103.74 kg/yr. | 32 |
| [L3](study_recovery.yaml) | Storage raises collection to 75%. [Compare against L2 storage](treatment.md#what-changes-when-storage-also-collects-more-manure) to isolate recovery. | 32 |
| [L4, L6, L7](inventory.md) | Reuse L2 regional results to test incomplete treatment and missing inventory. | 0 |
| [L5](../data/livestock/pasture/readme.md) | Compare grazing and fencing separately on pasture. | 4 |

See the [catalog](../studies.csv) for paths and report flags.
[Saved means](results.csv) report avoided mass as baseline minus scenario.
The [recovery comparison](treatment.md) reports L3 minus L2 export.
A positive difference means extra collection raised export.

## How the 11 records inform the experiments

The [record crosswalk](../data/livestock/inventory.csv) lists verification needs.

| Subwatershed | Records | Reported activity | Representation |
|---|---:|---|---|
| Headwaters, 050902021002 | 1 | Hogs | Regional swine stock |
| Cloverlick, 050902021202 | 5 | Cattle, mixed livestock, two poultry reports, dairy and miniature goats | Count cattle and chicken stocks once each. Exclude unresolved species and additional cohorts. |
| Backbone, 050902021204 | 1 | Horses | Managed time and offsite transfers |
| Poplar, 050902021201 | 1 | Mixed pasture including sheep | Grazing and exclusion fencing |
| Fivemile, 050902021102 | 2 | Rotational grazing and livestock support | Exclusion fencing only. Existing rotation earns no new credit. |
| Unlocated | 1 | Cattle | Unassigned. L7 omits Headwaters swine. |

Of ten points in the watershed, three intersected the 2,563-parcel layer
(one within a metre of its edge) and none intersected the 309 Fivemile
crop units. No points were moved. Coordinates remain private.

Verify drainage before linking a source to a station. Resolve PO4 versus
P04, the 0.8 km discrepancy between CLC locations and a possible Trimble
Run–Light Run split. See the [station crosswalk](../data/monitoring/readme.md)
and [field verification guide](../empirical/livestock/readme.md).

## What the numbers mean

**Keep manure, pasture and watershed totals separate.** The [manure budget](../data/livestock/readme.md)
assumes zero background and 100% delivery. Pasture includes nonanimal
sources on land already in the watershed analysis. These annual source
estimates cannot identify farm loads or stream delivery.
