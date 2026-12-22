# Fivemile enrollment and drainage checks

These tables test the geography and price
assumptions behind the three unrestricted [monitoring programs](../../monitoring/study.yaml). The [optional price run](../cases/price.yaml)
uses the original annual evaluator and budget with a separate payment table.
The reference fields and booked prices are unchanged.

**Mean TP avoided reverses order when the program reopens enrollment.**
Under the county schedule, nutrient management exceeds no-till by 32.22 kg/yr.
At the historical obligation ratios it trails by 66.00 kg/yr. Each program
leads in exactly eight of the 16 matched cases under **each** rate schedule.
The difference in mean benefit is sensitive to how much land can enroll.
The runs do not establish a statistically reliable winner.

## Rerun the payment sensitivity

From the repository root, with a fresh output directory, run

```bash
basin-bmp-run examples/east_fork/empirical/cases/price.yaml outputs/east_fork/empirical/price
basin-bmp-report outputs/east_fork/empirical/price
```

Compare with the three unrestricted programs at `all_crops`.
The same two inventory seeds, four parameter sets and two replicates per
inventory yield 16 paired cases per practice. Enrollment uses the same
$87,990 cap and rounds placement charges to cents. This run changes only
the 340 and 590 payment amounts. The 329 inventories and annual results
match the control exactly.

| Practice | Mean county acres | Mean revised acres | Mean revised spend | Mean revised TN avoided, kg/yr | Mean revised TP avoided, kg/yr |
|---|---:|---:|---:|---:|---:|
| No-till | 4,805 | 4,805 | $87,218 | 2,526 | 351.99 |
| Cover crop | 1,327 | 1,496 | $87,019 | 6,046 | 136.41 |
| Nutrient management | 3,451 | 2,734 | $87,460 | 9,610 | 285.99 |

[Reenrollment](reenrollment.csv) matches the two inventories for each
practice by seed and reconciles retained, added and removed IDs. Cover
crop adds three and seven units. Nutrient management loses 31 and 30.
The new sites selected for cover crop and the lost sites for nutrient
management explain the changes in modeled benefits. Each mass difference
is revised avoided mass minus reference avoided mass.

[Paired evaluations](paired_evaluations.csv) gives the 48 comparisons
by practice, inventory, parameter set and replicate. The two prices
use the same evaluation seeds and identical untreated baselines. For TP,
subtract no-till avoided mass from nutrient management at each matching
key. The 16 differences span −233.51 to +328.30 kg/yr at county prices
and −314.44 to +197.52 kg/yr at the historical ratios. These ranges
describe the cases sampled. Reused fields and response profiles preclude
treating them as 16 independent replications.

## Which land could contribute?

The 309 crop units total 3,635.75 ha, **890.36 ha more than the entire
drainage area** reported for FVC / M04S49. Even a group that fits inside
the reported area needs a drainage check. The provisional lower group
covers 840.35 ha. The published 65% row-crop share implies about 1,785 ha.
Land cover, dates and boundaries can differ. The gap alone gives no basis
for assigning additional parcels.

- Join [membership.csv](membership.csv) to the `parcels` layer of
  [reporting.gpkg](../../data/monitoring/reporting.gpkg) on `pid`.
  Area is projected polygon area in EPSG 32617 divided by 10,000.
  A 1 means membership, eligibility or simulated enrollment as named.
  The three cumulative flags come from `parcel_outlets` and the eligibility
  flag from `lower_340`. Fields beginning with `cps` identify the county
  inventories. Fields beginning with `price` identify the rerun. Both are
  hypothetical placements.
- Count the mutually exclusive `band` values once. The 35 upper, 26 added
  middle, 14 added lower and 234 other crop units sum to 309. The nested
  groups contain 35, 61 and 75 units. The 75 lower IDs exactly match
  `lower_340`. Recheck that identity after any remapping.
- [area_screen.csv](area_screen.csv) joins to the
  [station table](../../data/monitoring/stations.csv) by `station_key`
  against `key`. Multiply square miles by 258.9988110336 for hectares.
  The excess uses all 309 crop units minus total published drainage.
  Published crop shares are missing for the middle station. See the
  [screening method and primary survey records](../../data/monitoring/readme.md).

### How strongly does the network constrain membership?

[Drainage candidates](drainage_candidates.csv) enumerates 39
station–polygon pairs within 1 km using the projected `public_sites`
points. We reproduced the station drainage areas from the [February
2021 plan, Appendix A](https://dam.assets.ohio.gov/image/upload/epa.ohio.gov/Portals/35/tmdl/LAPs/Little%20Miami/EFLMR_LAP.pdf#page=35)
and [2012 survey, Table A-1](https://dam.assets.ohio.gov/image/upload/epa.ohio.gov/Portals/35/documents/East_Fork_LMR_2014_app.pdf#page=51).
The 1 km radius doubles the original 500 m search as a robustness check.

1. Project the 2,563 [parent polygons](../../statistical/deterministic/parcels.gpkg)
   to EPSG 32617. Measure point-to-polygon distance, trace `parcel_down`
   upstream from each candidate, include the candidate itself and sum the
   parent areas. Reject sets above reported total drainage or with no
   matching crop units. Compute `coverage_pct` as summed parent area
   divided by reported drainage times 100. These mapped units do not
   exhaust the drainage area.
2. At each radius, maximize the number of matching crop IDs, breaking
   ties by shortest distance and then lowest ID. Both searches reproduce
   exactly the original 35, 61 and 75 IDs. The selected parents account
   for 72.71%, 53.32% and 46.42% of the published drainage areas. All
   309 crop geometries are valid, with summed area and union area within
   0.000001 ha. Each crop polygon lies more than 99.99% within the parent
   with the same ID. The 147 multipart geometries deserve review before
   treating each unit as one field.
3. For the ambiguity check enumerate all triples whose full parent sets
   and crop IDs are both strictly nested from upper through lower. Four
   combinations pass at 500 m, ten at 1 km. The `*_matches_*` columns
   count triples including a unit in each group. The middle and lower
   memberships agree across all triples. At the headwater, 39 crop units
   change membership across the 500 m alternatives and 41 across the
   1 km alternatives. No unit appears at the headwater in every triple.
   Counts describe alternatives, with no probabilities assigned.

Before updating the groups, verify station identity, datum and contributing
polygons, including ditch, culvert and tile connections. Check the
[Five Mile pilot memo](https://dam.assets.ohio.gov/image/upload/epa.ohio.gov/Portals/35/nps/Approved%209-Element%20Plans/GladyRun-EFLMR.pdf#page=78)
against local drainage records. Local review found little support for
the automated tile classification, so the pilot excluded it from siting.
Flag split or ambiguous crop units. Keep a
record of each inclusion decision. Recheck the three full-area totals on
the same fields after changing only reporting groups. Rerun the restricted
program separately when eligibility changes.

## How sensitive is a fixed inventory to price?

The [price table](price_basis.csv) combines the
[FY 2025 payment and gross benchmarks](../../practices/costs.md) with the
Fivemile rows of Ohio EPA's [October 2026 final TMDL, Table 30](https://api.epa.gov/attains/documents/actions/21OHIO/OH-2026-001/230659#page=115).
The FY 2025 variant identifies the scenario used for the simulation.
The historical aggregates may mix variants. Blanks mean no benchmark
used here.

Table 30 labels its window FY 2018–23. Nearby prose describes four fiscal
years. Retain that discrepancy for review. The
[preliminary Table 21](https://dam.assets.ohio.gov/image/upload/epa.ohio.gov/Portals/35/tmdl/EastForkLMR_PMR_Final.pdf#page=83)
overlaps this window. Keep the two windows separate. Divide obligations by
reported acres for a historical reference in nominal dollars. Repeated
contracts and acres may be present. These ratios cannot establish paid
rates, implementation costs, annual adoption or unique acres.

The [source windows](obligation_windows.csv) preserve the overlapping
estimates for HUC 050902021102. The [November 2025 draft, Table 29](https://dam.assets.ohio.gov/image/upload/v1763752472/epa.ohio.gov/Portals/35/tmdl/EFLMR-TMDL-Draft.pdf#page=126)
and the October 2026 final Table 30 (printed page 101) report identical
entries for these practices. Treat the two editions as one observation.
The preliminary estimates are a cross-check only. Do not subtract the
tables to estimate enrollment in a single year.

[obligation_rates.csv](obligation_rates.csv) retains the county rate for
329 because Fivemile has no no-till amount in the table. For 340 and 590,
divide the final obligations by reported acres and round the quotient
to eight decimal places. The `county_standard` component name is retained
for input compatibility. Only 329 still uses the county schedule. There
is no inflation adjustment or inference about willingness to enroll.

[fixed_inventories.csv](fixed_inventories.csv) holds each enrolled set
fixed under the $87,990 cap. At the historical obligation ratios, both
cover crop inventories would leave about $10,700 to $10,900 unspent.
Both nutrient management inventories would **exceed the cap** by about
$21,500 to $23,200. A negative balance marks an infeasible purchase.
The recorded reductions describe the original fields. The optional payment
run above reopens enrollment to stay within budget. Verify contract terms
before using these assumptions for an actual offer.

1. Sum `design.cost_quantity_ha` for placements in each inventory. Divide
   by 0.40468564224 for acres. Check each quantity against its crop polygon.
   Count `lower_group_units` by intersecting enrolled IDs with the lower
   group. A crop unit can differ from a farmer's field or contract.
2. Use the stored inventory cost for `payment_usd`. Convert the gross
   rate and the eight-decimal historical ratio to USD/ha separately.
   Multiply each by each placement's unrounded hectares. Round each
   placement to cents, half up, before summing, just as in the
   [price ledger](../../tools/ledgers.py). Rounding after aggregation
   changes these benchmark totals by up to $0.06. Subtract public spending
   from $87,990 for each balance. A payment offsets some gross cost.
   Net farm costs also require yield changes, savings and other expenses.
3. For each inventory average the negative of each pollutant's annual
   `change` at outlet `1` over four parameter sets and two replicates.
   These repeated evaluations share one enrolled set. Across all three
   programs, the six inventory records and all 48 paired annual outputs
   agree with the monitoring study at `all_crops`. The maximum absolute
   difference for each evaluation covers all three pollutants and all
   three quantities (baseline, scenario and change). For each quantity
   the largest residual across middle = upper + added middle, lower =
   middle + added lower and full = lower + other crops was below
   0.000000002 kg/yr. These accounting checks do not validate drainage.

## Compare with Project 1a

The two cover crop inventories average 1,327 acres and avoid 5,351 kg TN
and 123 kg TP per year in the example. [Project 1a](https://dam.assets.ohio.gov/image/upload/epa.ohio.gov/Portals/35/nps/Approved%209-Element%20Plans/FivemileCreek-EastForkLittleMiami.pdf#page=56)
identifies about 1,363 priority acres. Its SWAT estimate for 1,400 acres
uses a median of 100 runs, 4,293 lb TN and 2,767 lb TP annually, or about
1,947 and 1,255 kg using 0.45359237 kg/lb. The example gives higher TN
and lower TP reductions. Both estimates are modeled. Request the ORD
Appendix A, treated polygons, baseline, practice definition, nutrient forms
and routing before attributing the difference. For enrollment, request
deidentified field-year records of eligible, offered, previously treated,
new and renewed acres, implementation dates, obligations, payments and
actual costs. Preserve any prior management already in baseline loads.

[Per-hectare comparison](project_1a.csv) divides the two pooled masses
by their respective land areas. In the example use the ratio of means
across the two equally weighted inventories. In the plan divide the
reported median by 1,400 × 0.40468564224 hectares. The example gives
9.96 versus 3.44 kg TN/ha/yr and 0.23 versus 2.22 kg TP/ha/yr. Matching
the acreage denominator leaves a large discrepancy. Indeed 2.22 kg of
TP avoided per hectare exceeds the statistical reference mean of 1.3 kg
TP generated per hectare before treatment. A uniform reference field
cannot reproduce that removal by increasing efficiency alone.

The project narrative emphasizes erodible field edges in two tributary
areas over a five-year cycle. The uniform program enrolls whole crop
units. Different source intensities, contributing area, loads transported
into field margins, delivery, legacy management and treatment boundaries
could all affect this comparison. The March 2021 file ends at references
page R-2. Its contents name Appendix A but the SWAT tables are absent.
Project 1b also uses a combined no-till and fertilizer-rate change as a
proxy for rotation. Neither project provides an isolated coefficient
for the model's annual practice. The $373,000 project estimate includes
a different scope and possible equipment support. Keep it separate from
an annual per-acre program payment.

## Reproduce the checks

For this equivalence check only, run the [original Fivemile study](../../fivemile/study.yaml)
alongside the [monitoring study](../../monitoring/study.yaml).
See the [external archive notes](../readme.md#reproduce-the-archived-comparisons)
for R07.
Within `outputs/east_fork/`, read the `inventories` and `evaluations`
tables in `runs/uniform_budget_<cps>/stream.sqlite` under both
`fivemile` and `monitoring`. Match by practice and inventory, then by
parameter set and replicate. Check each database against its run manifest.
The monitoring parcel file matched SHA-256
`95dc2ced53d50d681ab932ac9fa576cf7e5b2988bfab77913c441859a9e6a54f`.

The parent parcel file matched SHA-256
`953189e8427a4b6d7645a5d99bcbe101d79292962bbec3df77bf851af658c0ac`.
The current package labels the two fixed field exclusions in its metadata.
Its SHA-256 is `31e1922267b4839ba73d41b4a5d82268b2945e8cc3d062356e480a3ba60ccd46`.
The parcel geometries and eligibility rows are unchanged.
The October 2026 report matched SHA-256
`9491ee3af5e4b744192cccb9ddb738baa96cf7f472bc9ad3cc3701dd3b95ab3a`.
Use `outputs/east_fork/empirical/price/runs/uniform_budget_<cps>/stream.sqlite` from the rerun for
the revised records, matching keys before subtraction. A positive value in
a mass difference column means that the revised price case avoids more.
