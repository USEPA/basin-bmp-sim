# Which Ohio outlet records support a pathway change?

A daily join recovers part of the observed nutrient transport. Across the
40 Ohio outlet-years with full discharge records, the median share of
annual flow on days with a reported total phosphorus (TP) concentration
was 65.4% for surface outlets and 62.9% for tiles. A date can mark a
composite sample. Missing a calendar match can reflect sampling design,
a true gap or both. We use the join to diagnose coverage and keep its
partial masses out of the baseline load distributions.

## Match discharge, chemistry and management

The [ECB-WQ v1 release](https://doi.org/10.15482/USDA.ADC/27153825.v1)
includes three files. The [field methods](https://doi.org/10.1002/jeq2.20675)
describe storm sampling, flow-proportional surface composites and two-day
time-proportional tile composites with additional event samples at B and C.
The release contains 10,185 chemistry rows across A, B and C. The Ohio
complete-year subset contains 4,842 of these rows, including 21 missing
TN values and no below-detection flags in the two total columns.
The [file manifest](../sources.csv) records the source hashes.

1. Verify all B and C columns and dates in the [existing daily table](../../sources/ecb_wq_daily.csv)
   against [USDA discharge](https://ndownloader.figshare.com/files/49569036).
   Keep B in 2015–2022 and C in 2021–2022. Exclude the incomplete 2020
   record for C. B1, B3, C1 and C3 represent surface outlets. The even
   numbers represent tiles. Each depth already uses its own drainage area.
2. Join [USDA concentrations](https://ndownloader.figshare.com/files/49569033)
   by site, outlet and date as supplied. Average same-date numeric TOTALN
   and TOTALP values separately. Retain zeros, count missing and censored
   results separately and exclude both from the means. Do not replace total
   nutrients with nitrate or orthophosphate. Without bottle-specific flow,
   equal weights within a day are a diagnostic convention.
3. For each outlet, calendar year and analyte, sum daily discharge on dates
   with a numeric value and divide by total annual discharge. For each
   matched day multiply depth in mm by concentration in mg/L by 0.01 for
   kg/ha. Sum without inflating for unmatched days. A blank mass means no
   match to positive flow. The largest missed depth and a peak-day flag
   identify high-flow gaps.
4. Repeat once with missing concentrations assigned from the day immediately
   before or after within the same year. If both dates have results use
   their mean. Never propagate filled values. These two estimates test the
   effect of timing. They are neither uncertainty bounds nor annual loads.
5. Attach [management](https://ndownloader.figshare.com/files/49613214)
   by calendar year and field pair using the odd-numbered management key
   (B1 for B1/B2, B3 for B3/B4, similarly for C). List the recorded crops at
   planting and harvest and count fertilizer and tillage log entries.
   Zeros denote absent log entries. Pairing gives field context only. The
   [outlet areas differ](manage.md), and planting may precede the harvest
   year. Avoid inferring treatment absence or equal contributing areas.

## What changes with the timing rule?

The [outlet data](ecb_mass.csv) contain 80 rows, one each for TN and TP
at 40 outlet-years. The [coverage summary](ecb_coverage.csv) gives the
following results separately for each total. The coverage counts agree for
the two analytes, although some TN samples have missing results.

| Route | Outlet-years | Peak matched | Median coverage, same day | Median coverage, adjacent days allowed | Peak and ≥80% same day | Peak and ≥95% same day |
|---|---:|---:|---:|---:|---:|---:|
| Surface | 20 | 13 | 65.4% | 77.2% | 3 | 0 |
| Tile | 20 | 11 | 62.9% | 92.3% | 0 | 0 |

The 95% screen and peak-day requirement are conservative review choices
for this direct calendar join. They are not published quality criteria.
With adjacent dates allowed, four surface and two tile outlet-years reach
95% and also have same-day peak coverage. An annual estimator would still
need to account for the sample integration windows and flow weighting.
Before fitting annual distributions, verify sample periods and use event
or subdaily records to reconstruct missing high flows. See also the
[USGS load-estimation evaluation](https://pubs.usgs.gov/publication/sir20195084).

## A wider range for surface TP fractions

[Pease et al. (2018)](https://doi.org/10.1016/j.jglr.2017.11.009) report
a subsurface share of 0.69 with SD 0.27 for annual TP exported through
monitored pathways at 38 Ohio sites. Under a two-route approximation the
complement has mean 0.31 and the same SD. The East Fork model has an
additional unmeasured deep route. This test borrows only the dispersion
as a stress case for artificially drained fields.

The [paths configuration](../cases/paths.yaml) leaves the mean surface TP
fraction at 0.30 and changes its beta concentration from 8 to
0.30 × 0.70 / 0.27² − 1 = 1.88066. This gives SD 0.270 in place of
0.153. Directly matching 0.31 would instead imply concentration 1.93.
The conditional shallow mean stays at 4/7 with concentration 8. Total
parcel TP, TN pathways, deep allocation rule, eligibility, budget,
failure and response distributions are unchanged. The study continues
to sample two maps. The 0.70 shared-load probability is a scenario
choice and has no fitted correlation interpretation.

Run the [Fivemile reference](../../fivemile/study.yaml) and the optional
case with the [same commands and fresh output paths](../readme.md).
Compare estimates by inventory, parameter set and replicate. Annual
TP export with unit delivery sums the three initial paths. A change
in avoided TP can therefore be attributed to the allocation across
paths and the pathway-specific treatment it encounters.

## Results for the two sampled maps

[Paired results](pathway_pairs.csv) retain all 48 annual evaluations.
For each row the inventory digest, total cost and evaluation seed match.
Baseline mass for all three pollutants, and TN and TSS change, agree
within 1e-7 kg/yr. Both nutrient targets require at least 2,000 kg TN
and 100 kg TP avoided in an evaluation.

| Practice | Reference TP avoided | Wider TP split | Paired change | Both targets, reference → wider |
|---|---:|---:|---:|---:|
| No-till | 351.99 | 305.03 | −46.96 | 16/16 → 16/16 |
| Cover crops | 123.04 | 117.07 | −5.97 | 11/16 → 10/16 |
| Nutrient management | 384.21 | 363.08 | −21.14 | 16/16 → 16/16 |

All masses are annual kilograms. The three means retain the same order.
A wider distribution with an unchanged mean need not lower expected
benefit. The no-till paired changes range from −112.59 to +7.97 kg/yr
on these particular maps. Treat this as a test of finite-sample sensitivity.
