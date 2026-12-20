# Reconstructing the regional livestock inputs

The [seven studies](../../livestock/readme.md) use the local inventory for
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

The [exposure package](exposure.gpkg) drives L2, L4 and L6. L1 uses
[capture](capture.gpkg), L3 uses [recovery](recovery.gpkg) and L7 uses
[omission](omission.gpkg). These are input substitutions in the same
annual model. No calibration or local management frequencies are implied.
A minimum and maximum below define a uniform sensitivity range.

| Input | Setting and basis |
|---|---|
| Effective occupied days | 0–365 per cohort. Regional count times days represents managed head-days. This varies the share of regional animal time in the system once. Do not also reduce the count for vacancy. |
| Collection | 0–100% of production, except full collection in L1. The range spans unknown handling conditions. |
| Transfer out | 0–100% of collected mass, independently by region. Local destinations are unverified. |
| Retention of remaining mass | Headwaters TN 70–85% and TP 85–95%. Cloverlick TN 50–80% and TP 85–95%. Backbone TN 60–80% and TP 90–95%. |
| Annual surface export | 0–10% of applied TN and 0–4% of applied TP, unadjusted for runoff. These screening bounds range from zero to twice the 5% and 2% planning assumptions. They are uncalibrated. No added subsurface loss is modeled. |
| CPS 313 | 65% direct TN and 60% direct TP reduction. Only L3 additionally recovers 0–100% of the uncollected remainder. |
| CPS 590 | Surface response ranges of 15–45% for TN and 20–60% for TP in the [response table](../../statistical/stochastic/bmp_efficiency.csv). |
| Practice operation | All installed practices function. The studies compare conditional effects without failure, costs or budget constraints. |

Retention ranges transfer the complements of loss fractions in
[Purdue Extension ID-101, Table 1](https://www.extension.purdue.edu/extmedia/id/id-101.html).
The swine scenario uses deep-pit storage, the horse scenario manure pack,
and Cloverlick the envelope of manure pack and poultry litter. The
publication describes handling systems from excretion to application.
Using these as conditional post-collection retention factors is a
sensitivity assumption. Do not assign further collection losses from
that table. The field export fractions and recovery range have no
site-specific measurements.

## Reading the comparisons

All manure strategies use one deterministic placement set and evaluation
seed 1234. Four response profiles each have four conditional repeats.
These 16 draws demonstrate sensitivity. They do not supply 16 independent
estimates of BMP response. Use the same seed, parameter set and replicate
when comparing L2, L3, L4, L6 and L7. L1 fixes collection, changing the
draw sequence for other handling fractions. Compare L1 strategies within
that study. The [tests](../../tests/test_livestock.py) verify production,
untreated mass, treatment locations, regional totals and budget closure.

For more precise comparisons, increase the sampling effort and use
[independent replications](../../../../docs/independent_replications.md).
Supporting observations would still be needed to estimate actual losses.
