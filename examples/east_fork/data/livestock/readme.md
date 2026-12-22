# Reconstructing the regional livestock inputs

The [four studies](../../livestock/readme.md) use the local inventory for
geographic and animal-class selection. The [East Fork workbook](../../plet_rusle/reference/EastFork_plet_inputs.xlsx)
provides planning inputs for entire subwatersheds. None of its animal
counts are assigned to individual operations. See [pasture](pasture/readme.md)
for the separate land-based calculation.

## Class selection and exposure

The [inventory](inventory.csv) uses the order of the December 18 project list
and withholds names and point locations. Select distinct HUC12 and workbook
class pairs with a nonblank class. The [cohort table](cohorts.csv) maps
each selected pair to a source and receiving area. Join sheets 1 and 2 on the first 12 characters of
`WATERSHED`, preserving the leading zero. Read annual rain and wet days
from columns N and O. Multiply inches by 25.4 to obtain mm. These are
workbook climate inputs with an unspecified averaging period.
The workbook's `docProps/core.xml` records creation and modification on
September 21, 2026. The animal sheet lists model ID 61063. Neither
metadata item identifies the livestock census year or verifies
local occupancy. The [PLET guide, Appendix B](https://www.epa.gov/system/files/documents/2026-09/user-guide-full-guide-2026-update_508-combined-all.pdf#page=50)
describes a county allocation using pasture area. Verify any overrides
and source year before treating the workbook counts as observations.
The workbook has zero crop and pasture manure months. The separate
manure calculations here make explicit assumptions about local use.

| HUC12 and sheet row | Reference stock from sheet 2 | Regional area (ha) for lot runoff | Rain (mm/yr) | Wet days/yr |
|---|---|---:|---:|---:|
| 050902021002, row 3 | 4,883 swine | 0.68047 | 1,101.0392 | 153.633 |
| 050902021202, row 12 | 666 beef cattle and 393 chickens | 0.15833 | 1,214.1708 | 153.967 |
| 050902021204, row 14 | 76 horses | 0.03177 | 1,188.3390 | 147.167 |

The generic cattle and poultry reports leave production stages unresolved.
The workbook beef class and the model's layer excretion reference are
scenario choices. Do not infer broiler, layer or dairy status from a point.
One aggregate per HUC keeps repeated references to the same class from
multiplying its regional count. The two Cloverlick cohorts share collection,
handling and receiving land. The calculator applies a single density ceiling
and uncollected supply constraint to their combined mass. Splitting them into
separate facilities could change runoff. See [data needs](../../empirical/livestock/readme.md)
before interpreting treatment rankings locally.

The [EPA PLET guide, Appendix C, equation 64](https://www.epa.gov/system/files/documents/2026-09/user-guide-full-guide-2026-update_508-combined-all.pdf#page=70)
uses head counts and minimum area by class. For the selected classes the
coefficients in square feet per head are 15 for swine, 25 for beef cattle,
1 for chickens and 45 for horses. Multiply the sum of count times area by
0.000009290304 to obtain hectares. The [workbook test](../../tests/test_livestock.py)
first restores all classes and reproduces the FEEDLOTS column in acres for
all 18 HUC12s. It then checks the smaller selected-class footprints.
This arithmetic agreement does not verify any exposed yard area or census
year. A fixed footprint holds potential contributing area constant when
occupancy changes. The model uses the lowest paving class, represented by
0% and CN 91, as a sensitivity assumption. Workbook category 1 is not a
measured paved percentage.

Use the `Feedlots Reference` sheet's N and P factors for direct runoff and
the [ASAE excretion reference](../../statistical/stochastic/excretion_factors.csv)
for production. They have different units and roles. Fresh-manure TKN
approximates TN. TP uses elemental P. The [packaged mass balance](../../../../docs/bundled_models/animal_feeding_operations.md)
limits direct release to the uncollected supply. It provides no direct
lot TSS, and this isolated budget has zero background TSS.

## Geography and routing

In [areas.gpkg](areas.gpkg) each HUC12 from
[the PLET HUC layer](../../plet_rusle/deterministic/huc_parameters.gpkg)
is clipped to the [domain](../../plet_rusle/deterministic/domain.gpkg).
Intersect the [PLET polygons](../../plet_rusle/deterministic/parcels.gpkg)
classified as `cropland` in `input_land_cover` with each clipped HUC and
dissolve the intersections. This forms the candidate receiving unit.
Its numeric ID ends in 1. The remaining polygon, ending in 0, provides
a disjoint accounting unit for the regional lot source. Only the small
class-derived footprint determines lot runoff and storage placement area.
None of these polygons marks a verified yard or a specific manure contract.

| Region | Source PID | Receiver PID | Screened cropland (ha) |
|---|---:|---:|---:|
| Headwaters | 10020 | 10021 | 4,637.69 |
| Cloverlick | 12020 | 12021 | 3,683.26 |
| Backbone | 12040 | 12041 | 717.69 |

These are study-local IDs. Areas use UTM zone 17N. The explicit
`afo_manure_fields` relation keeps retained mass on the same HUC's
cropland. A transfer outside this system leaves the accounting boundary.
The model applies field treatment to the whole eligible aggregate. No
routing link crosses regions. Outlet points serve as labels. With unit
delivery and zero background, `total` equals both the sum over regions
and the sum of `direct` and `receivers`. Manure mass applied is an
intermediate quantity, of which only the exported fraction enters the
nutrient total.

## Handling and practice assumptions

A fixed reference management case makes it possible to compare
different collection systems at the same annual throughput. The
selected midpoints preserve the expected head-days and management
fractions of the broad sensitivity design. They do **not** preserve
the expected runoff, which is limited by both demand and uncollected
supply. No local management frequencies or occupancy histories were
available. Treat these settings as transparent conditional questions.

| Input | Setting and basis |
|---|---|
| Effective occupied days | 182.5 equivalent days per reference head. This puts 50% of the listed stock's annual head-days inside the managed system. It assumes occupancy throughout the runoff season at that mean exposure. The rest of the animal time falls outside this budget. |
| Collection before direct losses | [L2 exposure](exposure.gpkg) and [L3 recovery](recovery.gpkg) begin at 50%. [L1 capture](capture.gpkg) starts at 100%, a limiting case. |
| Transfer out | Half of collected mass leaves the modeled system before handling. The rest stays in that region. A transfer is a boundary flow. Its fate elsewhere is unknown. |
| Retention of remaining mass | Headwaters TN 70–85% and TP 85–95%. Cloverlick TN 50–80% and TP 85–95%. Backbone TN 60–80% and TP 90–95%. |
| Annual surface export | Uniform 0–10% of applied TN and 0–4% of applied TP. These uncalibrated bounds span zero to twice the 5% and 2% planning assumptions. Export has no runoff adjustment or subsurface component. |
| Storage (CPS 313) | 65% direct TN and 60% direct TP reduction. Only L3 recovers half the remaining uncollected mass, increasing total collection from 50% to 75%. |
| Nutrient management (CPS 590) | Surface response ranges of 15–45% for TN and 20–60% for TP in the [response table](../../statistical/stochastic/bmp_efficiency.csv). These transferred coefficients require verification for manure-specific timing, placement and application rates. |
| Operation | Installed practices function throughout the year. These comparisons have no failure, price or budget constraint. |

Retention ranges transfer the complements of loss fractions in
[Purdue Extension ID-101, Table 1](https://www.extension.purdue.edu/extmedia/id/id-101.html).
The swine scenario uses deep-pit storage, the horse scenario manure pack,
and Cloverlick the envelope of manure pack and poultry litter. The
publication describes handling systems from excretion to application.
Using these as conditional post-collection retention factors is a
sensitivity assumption. Do not assign further collection losses from
that table. Excretion, retention, field export and response remain
uncertain. An additional field loss pathway, a different manure destination
or displacement of an existing fertilizer application would change this
comparison.

## Broad uncertainty check

The original [exposure](uncertainty/exposure.gpkg) and
[recovery](uncertainty/recovery.gpkg) inputs use independent uniform
draws of 0–365 days by cohort, 0–100% collection and offsite transfer
by region, and 0–100% recovery of the remainder for L3. This deliberately
wide sensitivity is useful for detecting assumptions that change the
answer. It could include implausible combinations of practices. It
should have no probability weight attached to observed farms.

Each manure strategy uses one deterministic placement set and evaluation
seed 1234. Four response profiles each have four conditional repeats.
The 16 outcomes share responses. Use the [eight independent blocks and
replay instructions](../../livestock/treatment.md#replicate-the-contrast)
to compare storage arms. A change in management can shift draws for other
variables. Recheck matching within each input pair and avoid attributing
all changes between the two designs to a single factor.
