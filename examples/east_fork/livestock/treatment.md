# Storage, manure recovery and receiving fields

**Storage reduces lot runoff. Collecting more manure can raise field
losses.** L2 holds collection at 50% of production. L3 collects half
the remainder, raising collection to 75%. Half of collected manure
leaves the system in both cases.

## Compare the two pathways

Run [L2](readme.md#start-with-l2), then L3 from the repository root.

```bash
basin-bmp-run examples/east_fork/livestock/study_recovery.yaml outputs/east_fork/livestock_recovery
basin-bmp-report --diagnostics outputs/east_fork/livestock_recovery
```

Read `scenario.mean` for `direct`, `receivers` and `total` under
`metrics.TN_export` and `metrics.TP_export`. The table gives annual
nitrogen (TN) and phosphorus (TP) exports in kg/yr under [reference
management](../data/livestock/readme.md#handling-and-practice-assumptions).
Each strategy uses 16 matched outcomes and no budget constraint.

| Study and program | Direct TN | Field TN | Total TN | Direct TP | Field TP | Total TP |
|---|---:|---:|---:|---:|---:|---:|
| L2 current | 4,555.57 | 423.89 | 4,979.46 | 869.67 | 77.44 | 947.12 |
| L2 storage | 1,594.45 | 423.89 | 2,018.34 | 347.87 | 77.44 | 425.31 |
| L2 fields | 4,555.57 | 309.51 | 4,865.08 | 869.67 | 51.87 | 921.55 |
| L2 combined | 1,594.45 | 309.51 | 1,903.96 | 347.87 | 51.87 | 399.74 |
| L3 storage | 1,555.43 | 635.83 | 2,191.26 | 338.70 | 116.16 | 454.87 |
| L3 combined | 1,555.43 | 464.27 | 2,019.69 | 338.70 | 77.81 | 416.51 |

The comparator determines the answer.

- **Against L2 current**, L2 and L3 storage each lower total TP in all
  16 outcomes.
- **Against L2 storage**, L3 storage raises mean TP by 29.55 kg/yr.
  Field losses rise by 38.72 while direct losses fall by 9.17.
- **Across all receiving fields**, neither L3 strategy meets
  `decisions.all_targets` in any of 16 outcomes. This test requires
  no increase in either nutrient relative to untreated fields.
  It makes no regulatory determination.

Calculate differences before rounding.

## How much does lot contact matter?

The [Headwaters scenario](inventory.md) assigns 4,883 swine and 0.68047 ha
of potential exposure. All three regions reach the modeled TP concentration
ceiling at reference occupancy. Available manure can still limit runoff.

The [contact test](../tests/test_livestock.py) sets
`afo_hydrology.annual_precip_mm` to zero for PID 10020 in a copy of
`exposure.gpkg`. With no rain reaching Headwaters manure, storage avoids
134.86 kg TP/yr across all regions, down from 521.80. Collection and
field application stay fixed. L1's full collection also eliminates
direct losses but increases manure available for application.

Verify actual housing, contributing area, paving and drainage before
using the exposed case. The covered case assumes perfect isolation
and excludes spills.

## What changes when storage also collects more manure?

Subtract L2 storage from L3 storage for each matched outcome.
**Positive means more export with recovery.** Each design has eight
independent blocks of 16 pairs. The reference study above is block 1.
Changes and Monte Carlo standard errors (MCSE) are in kg/yr.

| Input design and nutrient | Direct change | Field change | Net change | Net MCSE | Higher net export |
|---|---:|---:|---:|---:|---:|
| Reference management, TN | −30.35 | +183.54 | +153.20 | 6.52 | 119/128 |
| Reference management, TP | −6.07 | +32.36 | +26.29 | 2.34 | 118/128 |
| Broad uncertainty, TN | −215.20 | +188.20 | −27.01 | 39.02 | 69/128 |
| Broad uncertainty, TP | −42.72 | +36.55 | −6.17 | 8.89 | 75/128 |

All eight reference blocks show higher mean TP. The broad design
allows low occupancy and near-complete collection. A few large direct
reductions outweigh many smaller increases, but the mean TP benefit
is smaller than one MCSE. Both designs test assumptions. Neither
estimates the frequency of these practices on farms.

### Replicate the contrast

1. Copy the example with relative paths intact. In [L2](study_treatment.yaml)
   and [L3](study_recovery.yaml), retain only `storage`. Add
   `independent_replications: {count: 8}` at the top level. Keep evaluation
   seed 1234. Run each copy with `basin-bmp-run` into a fresh directory.
2. Repeat in another copy using the [broad inputs](../data/livestock/readme.md#broad-uncertainty-check)
   from commit `85f3816`. Set `animal_operations` to `uncertainty/exposure.gpkg`
   in the [L2 formulation](../data/livestock/formulation_exposure.yaml) and
   `uncertainty/recovery.gpkg` in the [L3 formulation](../data/livestock/formulation_recovery.yaml).
3. Read `replications/<block>/runs/storage` with `load_retained_stream_results`.
   Pair by design, block, inventory, parameter set and replicate. Check
   matching evaluation seeds, inventory digests and baseline masses.
   Direct and field changes must sum to the total change.
4. Compare with the [saved block means](recovery_blocks.csv). Divide
   their sample standard deviation by √8 for MCSE. Count block 1 once.
   The tests replay block 1 and check both sets of summaries.

## Where does the mass go?

In `report/diagnostics/index.json`, find `afo_operation_budgets`.
Sum `final_` terms over three operations and average the 16 outcomes
(kg/yr). Production equals the next six columns combined. **Field
export is already part of applied mass.**

| Storage case | Produced | Offsite | Handling loss | Applied | Direct runoff | Direct treated | Unresolved residual | Field export |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L2 TN | 42,386.63 | 10,596.66 | 2,660.77 | 7,935.89 | 1,594.45 | 2,961.12 | 16,637.74 | 423.89 |
| L3 TN | 42,386.63 | 15,894.99 | 3,991.16 | 11,903.83 | 1,555.43 | 2,888.65 | 6,152.58 | 635.83 |
| L2 TP | 14,344.44 | 3,586.11 | 331.67 | 3,254.44 | 347.87 | 521.80 | 6,302.55 | 77.44 |
| L3 TP | 14,344.44 | 5,379.17 | 497.51 | 4,881.66 | 338.70 | 508.05 | 2,739.36 | 116.16 |

Direct runoff depends on both runoff demand and uncollected supply.
Collecting more may leave direct loss unchanged if supply still exceeds
demand. The L2 residual accounts for 44% of TP production. Its fate is
unknown. Trace offsite transfers before claiming watershed benefits,
since some may stay in the watershed.

## Could the receiving land accept the manure?

Under L3 storage, Headwaters receives 8,301 kg TN and 3,390 kg TP per
year on average. The same mass implies very different application rates.

| Assumed land available | TN (kg/ha/yr) | TP (kg/ha/yr) |
|---|---:|---:|
| All 4,637.69 screened ha | 1.79 | 0.73 |
| Illustrative 5% | 35.80 | 14.62 |

The model imposes no field capacity limit. For each draw, compare
post-handling mass with verified crop demand after other inputs on
the same nutrient basis. If either nutrient limits application, reduce
**both** nutrients proportionately. Record any fertilizer displaced and
the storage or destination of excess manure. No substitution credit
is assumed.

The [transfer test](../tests/test_livestock.py) sets `export_fraction`
to 2/3 in a temporary L3 input. This holds local manure before handling
at 25% of production (75% collected × 1/3 retained). Field export
returns to L2 storage levels of 423.89 kg TN and 77.44 kg TP per year.
Compare absolute exports because transfer also changes the baseline.
