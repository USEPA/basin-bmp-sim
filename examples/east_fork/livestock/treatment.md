# Where does treatment reduce nitrogen and phosphorus losses?

Under incomplete collection, storage reduces modeled direct runoff.
Additional collection sends more nutrients to receiving fields. In the
seeded comparison, storage with recovery lowers total annual TP export
while increasing receiving-field TP export in all 16 draws. With nutrient
management added, 9 of 16 draws avoid an increase in both field nutrients.

## Run L2, L3 and L4

Run each pair from the repository root with a fresh output directory.

```bash
basin-bmp-run examples/east_fork/livestock/study_treatment.yaml outputs/east_fork/livestock_treatment
basin-bmp-report --diagnostics outputs/east_fork/livestock_treatment
basin-bmp-run examples/east_fork/livestock/study_recovery.yaml outputs/east_fork/livestock_recovery
basin-bmp-report --diagnostics outputs/east_fork/livestock_recovery
basin-bmp-run examples/east_fork/livestock/study_targeting.yaml outputs/east_fork/livestock_targeting
basin-bmp-report --diagnostics outputs/east_fork/livestock_targeting
```

## L2 and L3. Where can storage move the loss?

Values are mean annual kg under the [specified sensitivity ranges](../data/livestock/readme.md).
Read `scenario.mean` for each location under `metrics.TN_export` or
`metrics.TP_export` in the decision report. The two program pairs share
animals, weather, receiving areas, handling and response draws. L3 adds
collection of a fraction of previously uncollected manure to CPS 313.

| Study and program | Direct TN | Field TN | Total TN | Direct TP | Field TP | Total TP |
|---|---:|---:|---:|---:|---:|---:|
| L2 current | 3,539.64 | 584.04 | 4,123.68 | 762.48 | 103.24 | 865.72 |
| L2 storage | 1,238.87 | 584.04 | 1,822.91 | 304.99 | 103.24 | 408.23 |
| L2 fields | 3,539.64 | 419.16 | 3,958.80 | 762.48 | 69.54 | 832.02 |
| L2 combined | 1,238.87 | 419.16 | 1,658.04 | 304.99 | 69.54 | 374.53 |
| L3 storage | 1,021.50 | 728.38 | 1,749.88 | 239.39 | 128.60 | 367.99 |
| L3 combined | 1,021.50 | 527.81 | 1,549.31 | 239.39 | 86.17 | 325.56 |

Rounding affects displayed sums. Check `decisions.all_targets.attained`
for the number of draws where neither nutrient increases across the
receiving areas as a group. A regional or field-specific increase can
still be hidden by an aggregate reduction. These checks use zero change
as the threshold and carry no regulatory interpretation.

## L4. Where would a single regional program act?

Apply both practices in one selected HUC12 while keeping all three groups
in the inventory. Read the negative of `change.mean` at `total`.

| Region treated | TN avoided (kg/yr) | TP avoided (kg/yr) |
|---|---:|---:|
| Headwaters | 1,792.07 | 362.80 |
| Cloverlick | 568.39 | 109.62 |
| Backbone | 105.18 | 18.77 |

The large swine reference stock and the assumed exposed area influence
the Headwaters result. The comparison changes both animal classes and
program scale. It cannot rank farms or cost effectiveness. The [coverage
study](inventory.md) tests the complementary programs.

## Check the mass balance

Follow `report/diagnostics/index.json` to the operation budgets and
assignments. For each draw and nutrient, sum direct runoff and the
exported part of land application. The sum equals `total`. Applied mass
is a transfer. Counting it again as an export would double count the
field loss. Compare the `final_` and starting terms, and use
`afo_manure_bmp_effects` to inspect added collection. Field treatment
applies to the updated mass. The [tests](../tests/test_livestock.py)
check both balances, regional coverage and matched draws.
