# Which MANAGE records can inform East Fork field loads?

Only **four Ohio watersheds in one experiment** meet the surface-only,
two-crop, joint TN and TP screen. They are the same four already used
for the [managed scenarios](readme.md). Keep these as sensitivities.
There is no second comparable Ohio experiment here to confirm a change
to the default rates or to estimate a distribution for untreated fields.

## Extraction and selection

The input was the 17 November 2021 Access copy of
[USDA MANAGE v6](https://doi.org/10.15482/USDA.ADC/1372907),
SHA-256 `6fc1a76169fd57652ba51c258a4a95d69109ed3906baf7538da0acf3ecce1063`.
The [screen](manage_screen.csv) partitions each agricultural mass table.
Inclusive ID ranges identify every accepted and rejected row. The
independent checks on extraction were consecutive unique keys, agreement
with all eight [previously extracted crop phases](../../sources/coshocton_surface.csv)
on site, crop, soil group, tillage, years, slope, area, runoff, soil loss,
TN and TP, and reproduction of the published regional medians below.

| Source table | Key | Records | Ohio |
|---|---|---:|---:|
| `ag runoff load Oct 2021` | Record ID | 507 | 71 |
| `drain load Apr 2018` | ID | 1,479 | 31 |

Use the average total N and total P columns in kg/ha per year. Preserve
zeros and leave missing values blank. The screen counts populated
total columns, so presence alone does not establish comparability.
Concentration and forestry tables are outside this crop-load calculation.

1. For Ohio runoff, separate pasture and meadow by the pasture tillage
   label, then split out all rows with a route other than `Surface Runoff`.
   Use land-use descriptions containing both corn and soy, ignoring case.
   Separate rotations that include wheat. The eight remaining phases
   all report both totals. Check their management before transferring them.
2. For a separate transfer check, screen the remaining states and
   provinces for surface runoff, both crop names and both totals.
   Exclude three 0.009 ha Iowa plot summaries spanning May 1997 to
   November 1998. Retain the two field-scale Missouri records only as
   comparators. This split uses crop, period, scale and pathway metadata.
   The Missouri records contributed nothing to the Ohio estimates.
3. For Ohio drainage, separate the two-crop system, oats-inclusive
   rotation and other crops. For the broader drainage table, require
   `Full year = Yes`, both crop names in land use and both total mass
   columns. No row meets those criteria together, even before matching
   soil, outlet, tillage or weather. The seven non-Ohio rows with TN
   alone are surface ditch records in Maryland.

The [runoff extract](manage_runoff.csv) retains the calculation inputs,
including the regional cross-check. The site field shortens Coshocton
watershed names to their numbers. Rotation labels summarize land use.
For each pollutant, weight crop phases within a watershed by recorded
watershed years, then weight watersheds equally. For the alternative
year weights, count each source-row mean once per reported watershed
year. This reconstructs a weighted distribution of **reported averages**.
It cannot recover variation across individual storms or years.
The [summary](manage_summary.csv) uses linearly interpolated site
quartiles at rank `1 + (n − 1) × probability`. The summary and comparison tables use
kg/ha/yr. Rows with different geographic scopes overlap.

| Runoff evidence | Units | Equal-site mean TN | Equal-site mean TP | Decision |
|---|---:|---:|---:|---|
| Ohio corn and soybean, rye after soybean | 4 watersheds | 11.350 | 0.825 | Existing managed sensitivity |
| Ohio corn, soybean and wheat | 3 watersheds | 10.050 | 1.679 | Clover, disking and cattle manure differ |
| Ohio two-crop fields with tile flag | 12 fields | 4.373 | 0.593 | Check field variability only |
| Missouri corn and soybean | 2 watersheds | 3.505 | 1.050 | External transfer check |

## What the regional median measures

For ecoregion 8.2, repeat the reported averages for their represented
years separately by constituent. TN has 76 years and a median of
2.965. TP has 82 years and a median of 0.252. These round to 3.0 and
0.25 in [Harmel et al., Table 2](https://doi.org/10.1002/ael2.20095).
The regional calculation includes all relevant land uses.

The route field labels **all 76 TN years and 78 of 82 TP years**
`Surface Runoff & Drainage`. The other four TP years are Wisconsin
alfalfa. The label describes monitoring context. It does not establish
whether a particular reported mass sums both routes. Do not substitute
these regional medians for the model's surface means or add a second
tile contribution without verifying the underlying outlet series.

Records 413–444 combine [King et al.](https://doi.org/10.2489/jswc.73.1.35),
[Pease et al.](https://doi.org/10.1016/j.jglr.2017.11.009) and
[Hanrahan et al.](https://doi.org/10.1007/s10705-019-09981-4) in the
database. Count each field once. Keep overlapping Ohio network records
out of independent validation unless site and year identities are resolved.

## Transfer error and spread

The [checks](manage_checks.csv) compare predictions to whole-watershed
averages for the same constituent and pathway. Error equals predicted
minus observed. Control is 7.50 TN and 0.39 TP. Pooled uses the other
three Ohio watersheds when holding one out and all four when testing
Missouri. Both phases of a held-out site stay together.

| Check | Control median absolute error | Pooled median absolute error |
|---|---:|---:|
| Ohio, four sites, TN | 4.700 | 5.867 |
| Ohio, four sites, TP | 0.460 | 0.133 |
| Missouri, two sites, TN | 3.995 | 7.845 |
| Missouri, two sites, TP | 0.660 | 0.225 |

Pooling improves TP error in both checks and increases TN error.
The pooled Ohio signed error averages zero by construction in the
leave-one-site-out calculation. Two of four withheld Ohio means fall
inside the other three sites' ranges for each nutrient. This describes
range overlap only. The fixed predictions have no predictive interval,
and the source means lack complete annual uncertainty estimates.

[Udawatta et al., pp. 1217–1221](https://townofgoshen.org/wp-content/uploads/2022/08/Udawatta-et-al_2002.pdf)
confirm the Missouri treatment-period TN and TP rates. Keep the source
database dates as supplied. Event exclusions following equipment
failures, flatter terrain, different management and the shared paired
study limit transfer. Site 109 alone gives small absolute errors there
(0.305 TN and 0.200 TP), but this comparison cannot establish local
accuracy. All four Ohio watersheds belong to one [study](https://doi.org/10.2136/sssaj2013.01.0045).
Its within-study check is separate from the external comparison.

## Dependence and transport

Group the twelve two-crop fields by their shared identifier prefix
[for a descriptive check](manage_pairs.csv). Median absolute differences
within the six pairs are 1.495 TN and 0.077 TP. The corresponding medians
across all 15 differences between pair means are 3.300 and 0.095.
Different reporting windows and management matter. The C and D fields
share soil group B and a no-till label, but C reports 19–33 ppm Mehlich 3
P and injected inorganic P, while D reports 312.6–411.9 ppm and surface
organic P. The large difference in pair means cannot be assigned to
proximity alone. Keep the 0.70 shared-draw probability as a sensitivity.

[Ohio drainage records](manage_drain.csv) 777–792 measure nitrate-N in
1987–90. The other 15 rows report nitrate-N and phosphorus in water and
sediment for 1969–78. The latter include other crops and bare soil.
Neither group provides matched total nitrogen and phosphorus for a
corn–soybean tile split. DeepDr and ShalDr are study labels and do
not map to model flow paths. Preserve those distinctions when using
[ECB-WQ discharge](ecb_discharge.csv). A common site letter is insufficient
to join across databases.

[King et al., Table 1](https://doi.org/10.1002/jeq2.20675) confirms that
ECB-B surface drainage areas span 8.8–9.8 ha versus 10.4–11.9 ha for
tile. At ECB-C they span 1.2–1.9 ha versus 2.2–2.7 ha. Neither pair of
area ranges overlaps. Both Ohio sites use corn and soybean. B compares
fertilizer placement under rotational tillage, while C reports baseline
monitoring with no-till and cover crops. Retain their outlet-specific
depths. The [chemistry match](pathways.md) checks coverage by outlet.
Keep separate denominators until a common contributing area can be established.

[USDA's account of Pease et al.](https://www.ars.usda.gov/research/publications/publication/?seqNo115=346027)
gives 69 ± 27% of annual TP and 81 ± 23% of annual discharge through
subsurface drains at 38 Ohio sites. A two-outlet approximation implies
a surface TP share of 0.31 with SD 0.27. For a beta distribution with
mean `m` and concentration `k`, the variance is `m × (1 − m) / (k + 1)`.
This yields `k ≈ 1.93` as a broad sensitivity anchor. The existing
0.30 and 8 imply SD 0.153. The study combines variability across sites
and conditions and does not observe a separate deep route. Keep that
comparison conditional on tile drainage and avoid applying it to TN.
