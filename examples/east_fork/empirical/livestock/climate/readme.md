# Does local rainfall change the livestock decision?

The two fixed operations export their full uncollected supply before
treatment with either rainfall input. Replacing the climate assumptions
alone leaves the combined program's annual benefit at **172.75 kg TN and
42.47 kg TP**. When storage also recovers half the uncollected manure,
the benefit reaches **213.58 kg TN and 55.66 kg TP**. A different
production estimate can change which lots exhaust their supply.

## Run a matched case

From the repository root, run any entry in the table. For example, the
two commands below use the host watershed climate in the coverage case.

```bash
basin-bmp-run examples/east_fork/empirical/cases/coverage.yaml outputs/east_fork/empirical/livestock/coverage
basin-bmp-report --diagnostics outputs/east_fork/empirical/livestock/coverage
```

Replace `coverage` in all three places with the case name for each
additional run. Use fresh directories. The [six original studies](../../../livestock/treatment.md)
include the [three inventory comparisons](../../../livestock/inventory.md).
Each of the first six rows preserves its original strategy files, seeds,
receiving fields, excretion distributions and treatment settings. Only
annual precipitation and wet days change. The four diet cases use the
climate treatment case as their immediate control.

| Case | Evaluations | What to compare |
|---|---:|---|
| [treatment](../../cases/treatment.yaml) | 4 | Direct facility treatment and receiving-field treatment |
| [recovery](../../cases/recovery.yaml) | 4 | Collection increases from 80% to 90% at treated sites |
| [coverage](../../cases/coverage.yaml) | 96 | Six programs, all with the same three operations |
| [inventory_omitted](../../cases/inventory_omitted.yaml) | 16 | Two active lots with the third footprint retained |
| [inventory_small](../../cases/inventory_small.yaml) | 32 | Add 15 cattle and compare original and expanded coverage |
| [inventory_large](../../cases/inventory_large.yaml) | 32 | Repeat with 28 cattle |
| [energy_750](../../cases/energy_750.yaml) and [energy_1100](../../cases/energy_1100.yaml) | 4 each | High-energy ration at two live weights in lb |
| [forage_750](../../cases/forage_750.yaml) and [forage_1100](../../cases/forage_1100.yaml) | 4 each | High-forage ration at the same weights |

After running the three inventory rows, use the [analysis](inventory_analysis.yaml)
to count joint hits against the original teaching limits of 140 kg TN
and 35 kg TP remaining per year.

```bash
basin-bmp-analyze examples/east_fork/empirical/livestock/climate/inventory_analysis.yaml outputs/east_fork/empirical/livestock/inventory/decision_report.json
```

## From host weather to potential runoff

The [parcel assignments](../../../plet_rusle/deterministic/parcels.gpkg)
in `parcel_huc` put hosts 1, 3 and 6 in HUC12 050902021002, Headwaters
East Fork Little Miami River. Each overlap is 1 within numerical precision.
In the [PLET workbook](../../../plet_rusle/reference/EastFork_plet_inputs.xlsx),
sheet 1, cells D3 and N3–O3 identify that HUC, 43.348 inches of annual
precipitation and 153.633 wet days. The workbook SHA-256 matches the
[rebuild record](../../../plet_rusle/rebuild.md). The original period
is unspecified. These watershed inputs carry no estimate of the
weather at any individual lot.

Each study-local GeoPackage uses the original `afo_hydrology` default
row, replacing 1,000 mm with 43.348 × 25.4 = 1,101.0392 mm and setting
`rain_days` explicitly instead of using 120. The statistical formulation
keeps its 0.90 rain correction, 0.50 fraction of wet days producing runoff
and zero initial abstraction. The workbook's event depth and reconstructed
corrections belong to the separate PLET formulation. No field export
adjustment is active here.

To reproduce the [water check](../host_runoff.csv), divide corrected
annual precipitation by the effective days to obtain event depth R.
Compute storage S = 25,400/CN − 254 in mm. Annual runoff equals
effective days × R²/(R + S). Multiply by 10 and the 0.05 ha footprint
for cubic metres. The original and local assumptions give 364.01 and
365.37 mm of runoff on lot 1 (CN 92), and 336.48 and 336.21 mm on
lot 2 (CN 91). More wet days reduce event depth even as total rain rises.

The [packaged equations](../../../../../docs/bundled_models/animal_feeding_operations.md#direct-feedlot-runoff)
scale maximum concentrations by the equivalent head count per acre
divided by 100, capped at one. Multiplying cubic metres by mg/L and
dividing by 1,000 gives kg of **demand before the supply cap**. The
two lots' modeled concentrations are assumptions. A check against
[measured pen losses](../readme.md#compare-those-thresholds-with-measured-pen-runoff)
shows why a closed balance alone cannot validate the demand.

## Change the production estimate separately

[Ohio State University Extension Bulletin 604, Table 1](https://agcrops.osu.edu/sites/agcrops/files/imce/fertility/bulletin_604.pdf#page=9)
reports fresh manure nutrients per head per day. These are planning
references with different diet and weight classes, without local sample
counts or uncertainty intervals. For each case, use the same 20 and 8
cattle for 365 days and replace the beef rows in the excretion
reference. Keep both PLET animal-equivalence factors at 1.

| Ration | Live weight (lb) | N (lb/day) | P₂O₅ (lb/day) | Combined TN avoided (kg/yr) | Combined TP avoided (kg/yr) |
|---|---:|---:|---:|---:|---:|
| High energy | 750 | 0.38 | 0.14 | 243.27 | 35.56 |
| High forage | 750 | 0.41 | 0.14 | 262.48 | 35.56 |
| High energy | 1,100 | 0.54 | 0.21 | 291.37 | 49.78 |
| High forage | 1,100 | 0.61 | 0.21 | 306.05 | 49.78 |

Multiply weight by 0.45359237 for kg. Divide P₂O₅ by 2.29 for
[elemental P](https://govdocs.nebraska.gov/epubs/U2300/T001-2006.pdf#page=96).
For each nutrient, multiply lb/head/day by 1,000 and divide by live
weight in lb to obtain kg per 1,000 kg per day. The pound-to-kg factors
cancel in this ratio. Nitrogen here uses the bulletin's N value while
the original reference uses TKN as a proxy. Compare within each run
against its own untreated load. For both 1,100 lb diets, lot 1 has more
N and P available than its rainfall-driven demand. Lot 2 remains
supply limited. A change in demand can therefore affect lot 1.

## Coverage and incomplete inventories

The [2022 Census of Agriculture, Ohio County Table 11, p. 15 of the PDF](https://www.nass.usda.gov/Publications/AgCensus/2022/Full_Report/Volume_1%2C_Chapter_2_County_Level/Ohio/st39_2_011_011.pdf#page=15)
reports 104 cattle on feed across seven Clinton County farms with 1–19
head and 85 across three with 20–49. The rounded class averages supply
two plausible herd sizes. The 552 beef cattle in workbook sheet 2, cell
E3 refer to a different population and geography. Neither source identifies
a missing operation. All footprints and handling histories remain synthetic.

In the coverage study, 45 of 48 active operation-draw pairs reach the
untreated N cap and 41 reach the P cap under either climate. With local
rainfall, extending the combined program to the third facility increases
mean annual TP avoided from 43.16 to 55.16 kg. Also treating field 6
increases it to 55.69 kg. This comparison keeps all three herds present.

In the inventory study, adding 28 previously uncounted cattle reduces
the share of TP avoided by the original plan from 68.5% to 40.5% under
local rainfall. That plan still avoids 43.16 kg TP per year in all
three cases. It meets both teaching limits in 14, 1 and 0 of 16 draws
for zero, 15 and 28 extra cattle respectively. Extended coverage
raises the last two counts to 10 and 6. All five counts match the
original climate. These contrasts depend on where the third herd sends
its manure.

## Audit the annual balances

The 184 reference and 200 optional evaluations matched receiver assignments,
production and final collection across each same-herd weather pair.
For all 384 evaluations, the maximum absolute discrepancy in nutrient
balance was below 3 × 10⁻¹³ kg. Both the component and report checks
agreed within 10⁻¹³ kg. These tolerances describe numerical agreement.

- [Program means](../climate_programs.csv) use `base` for original studies
  and `climate` for the optional inputs. For each program, nutrient and
  draw sum lot runoff and receiving-field export separately across
  operations. Check each against `afo_load_components` by pollutant,
  then check the mean sum against `decision_report.json` at location
  `1` or inventory location `total`. Avoided share divides the difference
  of the two means by the untreated mean. The cap counts use active
  operation-draw pairs with positive production and demand above supply
  at baseline or after the last placement. An omitted herd contributes
  no exposure to that denominator.
- [Operation means](../climate_balances.csv) summarize
  `afo_operation_budgets` by operation and state. Before averaging,
  reconcile each draw by inventory, parameter set, replicate and
  operation. Subtract offsite, handling loss, applied mass, direct
  runoff, direct treatment and uncollected residual from production.
  Check that direct runoff plus treatment equals the lesser of demand
  and uncollected supply. Applied mass already includes field export.
  Reconcile full precision before reading rounded CSV values.
- [Joint counts](../inventory_limits.csv) use the same draws for both
  nutrients. The column for field 6 comes from each individual
  study's test of no increase at that receiver. Field 6 is already
  included in `total`. Four parameter sets with four repeats give 16
  draws per stochastic program. These counts illustrate decision
  sensitivity and have no interpretation as precise attainment odds.
