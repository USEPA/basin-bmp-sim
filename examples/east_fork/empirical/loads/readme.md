# How much does the choice of reference field matter?

The managed rotation has four separately monitored watershed units, all in one
Ohio experiment. Only one shares the hydrologic soil group B assigned to
the 309 candidate hosts. Using that one site reverses the sign of the TN
difference from the statistical control. Soil group alone cannot identify
a better estimate. The single-site run tests how much the choice matters.

For a [cross-check of chemistry and flow](pathways.md), see the screened Ohio
outlet years and the sensitivity to variation in TP flow paths. The [EF-4
workbook audit](plet/readme.md) compares modeled runoff, gross erosion, sediment
delivery and the loads treated on identical land.

## Keep rotations together

[MANAGE v6](https://doi.org/10.15482/USDA.ADC/1372907) records 391–398 and
[Shipitalo et al.](https://doi.org/10.2136/sssaj2013.01.0045) describe
1990–2005. Use the existing [eight surface records](../../sources/coshocton_surface.csv)
and [extraction notes](../../sources/readme.md). The [database-wide review](manage.md) checks this selection against
all 1,986 agricultural runoff and drainage rows in the supplied database. In [rotation_sites.csv](rotation_sites.csv), give
eight years each to corn and soybean within a site, then equal weight
to the four site means. Columns beginning with `other_3` give the mean
after omitting the named site. They measure sensitivity to a single site.
All four sites helped define the original case, so they cannot provide
independent validation. Contouring and rye already enter the measurements.

| Annual surface rate in kg/ha | TN | TP |
|---|---:|---:|
| Statistical background | 7.50 | 0.390 |
| Managed, all four sites | 11.35 | 0.825 |
| Managed, site 109 alone | 3.20 | 0.850 |
| Managed, other three sites | 14.07 | 0.817 |

## Run the one-site alternative

The [group B configuration](../cases/group_b.yaml) points to
[group_b.gpkg](group_b.gpkg) and preserves the original file. Run it alongside
[the managed source study](../../science/sources/readme.md). Compare baseline mass at outlet 1 with the pooled run and
[the unmodified statistical background](../../science/sources/study_stat.yaml).
There are no placements. Each run has equal baseline and scenario.
The contrast across runs is a change of source assumptions.

The optional file inherits the original 2,563 hosts and nine default
rows. Only the 618 host-specific surface TN and TP entries in
`input_pollutant_load_rate` change, along with their notes and table date.
For each host recover its cropped fraction as
`(pooled parcel rate − background rate) / (pooled site rate − background rate)`.
Both nutrients give the same fraction within 1e-10. Clip numerical noise
at 1. Rebuild each rate as
`background rate + fraction × (site 109 rate − background rate)`.
The 3,635.75 ha intersection receives the change once. Keep the two
subsurface routes and TSS unchanged. Check the total difference from
pooling with −8.15 kg TN/ha and +0.025 kg TP/ha times the intersection.
No new credit for existing management or inferred delivery is applied.

## Separate discharge from nutrient mass

[ECB-WQ](https://doi.org/10.15482/USDA.ADC/27153825.v1) and
[King et al.](https://doi.org/10.1002/jeq2.20675) describe the Ohio sites.
The [annual table](ecb_discharge.csv) uses [daily depths](../../sources/ecb_wq_daily.csv).
Require one row per calendar date with nonnegative precipitation and all
four outlets present. Sum each series separately and leave incomplete
years blank. C has 92 complete days in 2020. B contributes eight years
and C contributes two.

| Annual discharge in mm | Surface, outlets 1 and 3 | Tile, outlets 2 and 4 |
|---|---:|---:|
| B | 41.70 | 193.91 |
| C | 34.23 | 114.11 |
| Equal weight for each of 20 outlet-years per route | 40.21 | 177.95 |
| Equal weight for each of two sites | 37.97 | 154.01 |

These records support a check on hydrology only. Drainage footprints
can differ. Do not calculate a nutrient pathway split from these depths,
use a regional ratio to rescale East Fork runoff, or treat the deep route
as observed. A field-rate update needs verified prior management,
concurrent flow and constituent-specific loads on matching areas, a
record of incomplete storms and sites reserved before fitting.
