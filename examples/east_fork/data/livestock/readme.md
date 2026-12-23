# Reconstructing the regional livestock inputs

Local reports determine which animals and places the [studies](../../livestock/readme.md)
cover. The [East Fork PLET workbook](../../plet_rusle/reference/EastFork_plet_inputs.xlsx)
supplies regional stock and climate. Assigning those counts to a single
farm would overstate what the inventory establishes. [Pasture](pasture/readme.md)
uses a separate calculation.

## Class selection and exposure

1. In the [December 18 inventory](inventory.csv), keep each distinct
   HUC12 and nonblank workbook class once. The [cohort table](cohorts.csv)
   links each pair to a source and receiving area. The inventory preserves
   list order and withholds names and coordinates.
2. Join workbook sheets 1 and 2 on the first 12 characters of `WATERSHED`,
   retaining leading zeros. Read annual rain and wet days from columns N
   and O. Multiply inches by 25.4 for mm. The averaging period is unknown.
3. Confirm the stock year and any overrides. The workbook metadata date
   (September 21, 2026) and model ID 61063 do not identify the census.
   The [PLET guide, Appendix B](https://www.epa.gov/system/files/documents/2026-09/user-guide-full-guide-2026-update_508-combined-all.pdf#page=50)
   describes allocation from county counts by pasture area. The workbook
   lists zero manure months on crops and pasture. Local use below is assumed.

| HUC12 and sheet row | Reference stock from sheet 2 | Regional area (ha) for lot runoff | Rain (mm/yr) | Wet days/yr |
|---|---|---:|---:|---:|
| 050902021002, row 3 | 4,883 swine | 0.68047 | 1,101.0392 | 153.633 |
| 050902021202, row 12 | 666 beef cattle and 393 chickens | 0.15833 | 1,214.1708 | 153.967 |
| 050902021204, row 14 | 76 horses | 0.03177 | 1,188.3390 | 147.167 |

Cloverlick's cattle and poultry reports leave production stages unknown.
The study assumes beef cattle and layer excretion. Both classes share
collection, handling, receiving land, a density ceiling and a supply
limit. Splitting the facilities could change runoff. [Verify these
conditions](../../empirical/livestock/readme.md) before ranking treatments.

[PLET Appendix C, equation 64](https://www.epa.gov/system/files/documents/2026-09/user-guide-full-guide-2026-update_508-combined-all.pdf#page=70)
assigns 15, 25, 1 and 45 square feet per swine, beef animal, chicken
and horse respectively. Sum count × area across classes and multiply by
0.000009290304 for hectares. The [test](../../tests/test_livestock.py)
reconstructs `FEEDLOTS` in acres for all classes across 18 HUC12s, then
checks the selected footprints. The model keeps these areas fixed as
occupancy varies and assumes 0% paving (CN 91) for workbook category 1.
Actual exposure and paving remain unknown.

Use `Feedlots Reference` N and P factors for direct runoff and
[ASAE excretion factors](../../statistical/stochastic/excretion_factors.csv)
for production. Fresh-manure TKN approximates total nitrogen (TN).
Total phosphorus (TP) uses elemental P. The [mass balance](../../../../docs/bundled_models/animal_feeding_operations.md)
caps direct losses at uncollected supply. Lot and background suspended
solids are both zero here.

## Geography and routing

To reconstruct [areas.gpkg](areas.gpkg), clip each [HUC12](../../plet_rusle/deterministic/huc_parameters.gpkg)
to the [domain](../../plet_rusle/deterministic/domain.gpkg). Intersect
[parcels](../../plet_rusle/deterministic/parcels.gpkg) labeled `cropland`
in `input_land_cover` with each clipped HUC. Dissolve the intersections
to form one candidate receiving area per region. The remainder represents
the source. Only the class-derived lot footprint determines runoff and
storage area. These polygons identify no verified yards or contracts.

| Region | Source PID | Receiver PID | Screened cropland (ha) |
|---|---:|---:|---:|
| Headwaters | 10020 | 10021 | 4,637.69 |
| Cloverlick | 12020 | 12021 | 3,683.26 |
| Backbone | 12040 | 12041 | 717.69 |

IDs are local to this study. Areas use UTM zone 17N. The
`afo_manure_fields` table assigns retained manure to cropland within its
region. Treatment covers the entire eligible aggregate. Transfers leave
the accounting boundary. No routing crosses regions. Outlet points label
groups. With unit delivery and zero background, `total` equals the sum
over regions or `direct` plus `receivers`. Count only the exported share
of applied manure.

## Handling and practice assumptions

L2 and L3 begin with occupancy, collection and transfer fixed at the
midpoints of the broad ranges below. These choices preserve mean
head-days and fractions. Runoff can still change because supply limits
losses. Local management histories were unavailable.

| Input | Setting and basis |
|---|---|
| Occupancy | 182.5 equivalent days per head. Half the annual head-days enter the budget, spread across the runoff season. |
| Collection | [L2](exposure.gpkg) and [L3](recovery.gpkg) start at 50%. [L1](capture.gpkg) starts at 100%. |
| Transfer | Half the collected mass leaves before handling. Its destination is unknown. |
| Retention after transfer | Headwaters TN 70–85%, TP 85–95%. Cloverlick TN 50–80%, TP 85–95%. Backbone TN 60–80%, TP 90–95%. |
| Annual field export | Uniform 0–10% of applied TN and 0–4% of applied TP, spanning zero to twice the 5% and 2% planning values. Uncalibrated surface losses only, with no runoff adjustment. |
| Storage (CPS 313) | Direct TN falls 65% and TP 60%. L3 also collects half the remainder, raising collection to 75%. |
| Nutrient management (CPS 590) | [Surface reductions](../../statistical/stochastic/bmp_efficiency.csv) of 15–45% TN and 20–60% TP. Verify for local manure timing, placement and rates. |
| Operation | Practices function all year. No failure, price or budget constraint. |

Retention equals one minus the loss fraction in [Purdue Extension
ID-101, Table 1](https://www.extension.purdue.edu/extmedia/id/id-101.html).
The scenarios assume deep pits for swine, manure packs for horses
and the combined range for packs and poultry litter in Cloverlick.
Applying excretion-to-application
values after collection is an assumption. Do not deduct collection
losses from that table again. Excretion, retention, field export and
response remain uncertain.

## Broad uncertainty check

The original [exposure](uncertainty/exposure.gpkg) and
[recovery](uncertainty/recovery.gpkg) inputs draw independent uniform
values for days (0–365 per cohort), collection and offsite transfer
(0–100% per region), and L3 recovery (0–100% of the remainder).
These extremes test sensitivity and may combine incompatible practices.
They give no farm-level probabilities.

Each manure strategy fixes placement and uses evaluation seed 1234.
The 16 outcomes share four response profiles, each repeated four times.
Use [eight independent blocks](../../livestock/treatment.md#replicate-the-contrast)
for storage comparisons. Check pairing within each design. Changing
management can also shift draws for other variables.
