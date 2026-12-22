# Storage, manure recovery and receiving fields

The additional value of **collecting manure** depends on its destination.
The treatment comparison isolates three regional sources, their receiving
land and the effect of storage on runoff. The recovery comparison asks
what happens if storage also diverts manure from the lot to those fields.

## Compare the two pathways

Run [L2](readme.md#start-with-l2) first. The optional L3 study adds
collection of half the previously uncollected manure. From the repository
root, use a separate output folder.

```bash
basin-bmp-run examples/east_fork/livestock/study_recovery.yaml outputs/east_fork/livestock_recovery
basin-bmp-report --diagnostics outputs/east_fork/livestock_recovery
```

These are mean annual **exports**, kg/yr, under the
[reference management assumptions](../data/livestock/readme.md#handling-and-practice-assumptions).
Read `scenario.mean` for each location under `metrics.TN_export` or
`metrics.TP_export` in the decision report. There are 16 aligned
outcomes per strategy and no budget constraint.

| Study and program | Direct TN | Field TN | Total TN | Direct TP | Field TP | Total TP |
|---|---:|---:|---:|---:|---:|---:|
| L2 current | 4,555.57 | 423.89 | 4,979.46 | 869.67 | 77.44 | 947.12 |
| L2 storage | 1,594.45 | 423.89 | 2,018.34 | 347.87 | 77.44 | 425.31 |
| L2 fields | 4,555.57 | 309.51 | 4,865.08 | 869.67 | 51.87 | 921.55 |
| L2 combined | 1,594.45 | 309.51 | 1,903.96 | 347.87 | 51.87 | 399.74 |
| L3 storage | 1,555.43 | 635.83 | 2,191.26 | 338.70 | 116.16 | 454.87 |
| L3 combined | 1,555.43 | 464.27 | 2,019.69 | 338.70 | 77.81 | 416.51 |

Compared with no added practice, both storage packages lower total
TP in all 16 outcomes. Compared with **storage alone**, adding collection
increases mean total TP by 29.55 kg/yr. Use unrounded values for
differences. Both L3 strategies miss the `decisions.all_targets`
criterion in all 16 draws. It requires no increase in either TN or TP
export from the combined receiving land relative to the untreated
baseline. It cannot establish regulatory attainment.

## How much does lot contact matter?

The Headwaters area's 4,883 reference swine and 0.68047 ha of potential
exposure explain much of the [regional difference](inventory.md).
All three regional TP concentrations reach the model ceiling under the
reference head-days. Available supply can still constrain runoff. Verify
contributing area, paving, drainage to control systems and housing before
using these results to allocate resources.

The [contact test](../tests/test_livestock.py) sets effective rainfall
on the Headwaters lot to zero in a copy of `exposure.gpkg`
(`afo_hydrology.annual_precip_mm` for PID 10020). This represents an
idealized covered source with no contact between precipitation and
manure. It leaves regional weather elsewhere, collection and field
application unchanged. Storage would then avoid only 134.86 kg TP/yr
across the three regions, compared with 521.80 in the exposed case.
This is a boundary check. It does not estimate performance of an
actual structure or account for spills. **Full collection** in L1 is
a different limit. It also removes uncollected supply and increases
the mass available for field application.

## What changes when storage also collects more manure?

Subtract L2 storage export from L3 storage export on each matched draw.
Positive values mean **more export** with recovery. The table averages
eight independent block means per input design. Each block has 16 paired
outcomes. Block 1 of the reference case is the storage pair above.

| Input design and nutrient | Direct change | Field change | Net change | Net MCSE | Higher net export |
|---|---:|---:|---:|---:|---:|
| Reference management, TN | −30.35 | +183.54 | +153.20 | 6.52 | 119/128 |
| Reference management, TP | −6.07 | +32.36 | +26.29 | 2.34 | 118/128 |
| Broad uncertainty, TN | −215.20 | +188.20 | −27.01 | 39.02 | 69/128 |
| Broad uncertainty, TP | −42.72 | +36.55 | −6.17 | 8.89 | 75/128 |

All changes and Monte Carlo standard errors (MCSE) are in kg/yr.
The supplied broad ranges permit near-complete collection and low
occupancy. In that design, a few large direct reductions can outweigh
many smaller increases. The mean TP improvement is smaller than one
MCSE. In the reference case all eight block means show higher net TP.
The contrast demonstrates sensitivity to management assumptions. Neither
design represents measured frequencies of real management systems.

### Replicate the contrast

1. Copy the example to a scratch location with its relative paths intact.
   In [L2](study_treatment.yaml) and [L3](study_recovery.yaml) keep only
   `storage` and add `independent_replications: {count: 8}` at the top
   level. Leave the evaluation base seed at 1234. Run both copies into
   fresh output directories using `basin-bmp-run`.
2. For the broad design, in a separate copy set `animal_operations` to
   `uncertainty/exposure.gpkg` in [the L2 formulation](../data/livestock/formulation_exposure.yaml)
   and `uncertainty/recovery.gpkg` in [the L3 formulation](../data/livestock/formulation_recovery.yaml).
   Repeat step 1. The [broad inputs](../data/livestock/readme.md#broad-uncertainty-check)
   are retained from commit `85f3816`.
3. Within each design read `replications/<block>/runs/storage` via
   `load_retained_stream_results`. Align on block, inventory, parameter
   set and replicate. Verify evaluation seeds, inventory digests and
   baseline masses match before differencing. Compare the direct and
   receiving-field sums with the total for every pair.
4. Check the [block means](recovery_blocks.csv). Divide the sample
   standard deviation of the eight paired block means by √8 for MCSE.
   This measures simulation precision conditional on the inputs. The
   tests replay the first block of both designs and check the saved
   summaries. Count block 1 once.

## Where does the mass go?

Follow `report/diagnostics/index.json` to `afo_operation_budgets`.
Sum each term across the three operations and average the 16 outcomes.
Use the `final_` terms for treated cases. All masses are kg/yr. Each
row accounts for production across the next six columns. Field export
in the last column is already part of application.

| Storage case | Produced | Offsite | Handling loss | Applied | Direct runoff | Direct treated | Unresolved residual | Field export |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L2 TN | 42,386.63 | 10,596.66 | 2,660.77 | 7,935.89 | 1,594.45 | 2,961.12 | 16,637.74 | 423.89 |
| L3 TN | 42,386.63 | 15,894.99 | 3,991.16 | 11,903.83 | 1,555.43 | 2,888.65 | 6,152.58 | 635.83 |
| L2 TP | 14,344.44 | 3,586.11 | 331.67 | 3,254.44 | 347.87 | 521.80 | 6,302.55 | 77.44 |
| L3 TP | 14,344.44 | 5,379.17 | 497.51 | 4,881.66 | 338.70 | 508.05 | 2,739.36 | 116.16 |

The packaged model caps direct loss by both empirical runoff demand
and uncollected supply. Extra collection may change only field loss if
enough supply remains. The unresolved TP residual in L2 is 44% of
production. Its later fate is unknown. The balance alone cannot establish
retention or stream delivery. Verify the destination of transferred mass,
including transfers elsewhere in the watershed, before counting a local
reduction as a watershed benefit.

## Could the receiving land accept the manure?

The receiving polygons are broad cropland screens. Under L3 storage,
Headwaters averages 8,301 kg TN and 3,390 kg TP applied per year.
Spread across 4,637.69 ha that gives 1.79 kg TN and 0.73 kg TP per ha.
If only 5% is available, the same mass would require about 35.80 and
14.62 kg/ha respectively. The 5% value illustrates acreage sensitivity.
The linear export calculation alone cannot reject an excessive rate.

For each nutrient, sum the available capacity across verified fields
after subtracting fertilizer, previous manure and other inputs already
meeting demand. Convert application and crop need to a common nutrient
basis. Compare capacity with post-handling mass in each draw. If either
nutrient limits application, reduce the allocation of **both** nutrients
from that manure stream. Document storage or hauling for any remainder
and any fertilizer displaced. No measured capacity or substitution
credit is assumed here.

As a limiting check, hold locally retained manure at L2's share of
production before handling. Collection rises from 50% to 75%, so transfer
out must rise from half to two thirds to keep the local share at 25%.
The [transfer test](../tests/test_livestock.py) changes `export_fraction`
to 2/3 in a temporary L3 input. Absolute receiving-field export returns
to 423.89 kg TN and 77.44 kg TP per year. Compare the storage outcomes
directly because changing transfer also changes the untreated baseline.
