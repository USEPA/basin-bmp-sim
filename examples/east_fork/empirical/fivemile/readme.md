# Fivemile enrollment and drainage checks

Changing the offer changes who can enroll. Across the three unrestricted
[monitoring programs](../../monitoring/study.yaml), nutrient management
averaged **32.22 kg/yr more total phosphorus (TP) avoided than no-till**
under county payments. With [historical obligations per acre](../cases/price.yaml)
and new enrollment it averaged **66.00 kg/yr less**. Each practice
led in 8 of 16 paired outcomes under either schedule. These runs cannot
establish a reliable winner.

## Rerun the payment sensitivity

From the repository root, with a fresh output directory, run

```bash
basin-bmp-run examples/east_fork/empirical/cases/price.yaml outputs/east_fork/empirical/price
basin-bmp-report outputs/east_fork/empirical/price
```

Compare with `all_crops` at the same $87,990 cap. Only cover crop (340)
and nutrient management (590) payments change. No-till (329) inventories
and results match exactly. Two inventories × four parameter sets × two
replicates give 16 matched outcomes per practice. Charges round to cents.

| Practice | Mean county acres | Mean revised acres | Mean revised spend | Mean revised TN avoided, kg/yr | Mean revised TP avoided, kg/yr |
|---|---:|---:|---:|---:|---:|
| No-till | 4,805 | 4,805 | $87,218 | 2,526 | 351.99 |
| Cover crop | 1,327 | 1,496 | $87,019 | 6,046 | 136.41 |
| Nutrient management | 3,451 | 2,734 | $87,460 | 9,610 | 285.99 |

[Reenrollment](reenrollment.csv) by seed adds three and seven cover crop
units and removes 31 and 30 nutrient management units. Positive mass
differences mean more avoided under revised prices.

In the [48 paired evaluations](paired_evaluations.csv), match practice,
inventory, parameter set and replicate. Seeds and untreated baselines agree.
The TP advantage of nutrient management over no-till spans −233.51 to
+328.30 kg/yr at county prices and −314.44 to +197.52 at historical ratios.
Shared fields and response profiles make these 16 contrasts dependent.

## Which land could contribute?

The 309 units span 3,635.75 ha, **890.36 ha more than the entire FVC /
M04S49 drainage**. The provisional lower group occupies 840.35 ha.
The reported 65% row-crop share implies about 1,785 ha. Check land cover,
dates and drainage boundaries before assigning additional fields.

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

[Drainage candidates](drainage_candidates.csv) lists 39 station–polygon
pairs within 1 km of projected `public_sites` points, twice the original
radius. Compare station areas in the [2021 plan, Appendix A](https://dam.assets.ohio.gov/image/upload/epa.ohio.gov/Portals/35/tmdl/LAPs/Little%20Miami/EFLMR_LAP.pdf#page=35)
and [2012 survey, Table A-1](https://dam.assets.ohio.gov/image/upload/epa.ohio.gov/Portals/35/documents/East_Fork_LMR_2014_app.pdf#page=51).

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

Verify station identity, datum, ditches, culverts and tiles. The
[Five Mile pilot memo](https://dam.assets.ohio.gov/image/upload/epa.ohio.gov/Portals/35/nps/Approved%209-Element%20Plans/GladyRun-EFLMR.pdf#page=78)
excluded automated tile classification after local review. Document
ambiguous or split units. Remapping alone should preserve unrestricted
totals. Rerun the restricted program if eligibility changes.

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

For HUC 050902021102 the [source windows](obligation_windows.csv)
overlap. The [November 2025 draft, Table 29](https://dam.assets.ohio.gov/image/upload/v1763752472/epa.ohio.gov/Portals/35/tmdl/EFLMR-TMDL-Draft.pdf#page=126)
and final Table 30 (printed p. 101) agree. Count them once. Subtracting
the preliminary figures cannot isolate a year's enrollment.

[obligation_rates.csv](obligation_rates.csv) retains the county rate for
329 because Fivemile has no no-till amount in the table. For 340 and 590,
divide the final obligations by reported acres and round the quotient
to eight decimal places. The `county_standard` component name is retained
for input compatibility. Only 329 still uses the county schedule. There
is no inflation adjustment or inference about willingness to enroll.

Repricing [fixed fields](fixed_inventories.csv) preserves reductions.
Cover crops leave $10,700–$10,900 of $87,990 unspent. Both nutrient
management plans **exceed the cap** by $21,500–$23,200 (negative balance).
The optional payment run instead reopens enrollment. Verify contract terms
before making an offer.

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
3. Average each pollutant's negative `change` at outlet `1` over four
   parameter sets and two repeats per inventory. The six reference
   inventories and 48 outcomes agree with `all_crops`. Check baseline,
   scenario and change for all pollutants. Residuals for middle = upper +
   added middle, lower = middle + added lower and full = lower + other
   crops stayed below 2 × 10⁻⁹ kg/yr. Agreement checks arithmetic only.

## Compare with Project 1a

| Cover crops | Acres | TN avoided, kg/yr | TP avoided, kg/yr | TN and TP avoided, kg/ha/yr |
|---|---:|---:|---:|---:|
| Uniform example, two-inventory mean | 1,327 | 5,351 | 123 | 9.96 and 0.23 |
| [Project 1a](https://dam.assets.ohio.gov/image/upload/epa.ohio.gov/Portals/35/nps/Approved%209-Element%20Plans/FivemileCreek-EastForkLittleMiami.pdf#page=56), median of 100 SWAT runs | 1,400 | 1,947 | 1,255 | 3.44 and 2.22 |

Both rows are modeled. The project identifies 1,363 priority acres but
uses 1,400 for its load estimates. [Per-hectare values](project_1a.csv)
divide the example's mean loads by mean area, and SWAT's median loads
(4,293 and 2,767 lb × 0.45359237) by 1,400 × 0.40468564224 ha.
The project's 2.22 kg TP/ha/yr reduction exceeds the reference source
mean of 1.3. Increasing efficiency alone cannot explain the gap.

Project 1a targets erodible field edges in two tributaries over five
years. The example enrolls whole units. Check contributing areas, imported
loads, nutrient forms, baseline management, routing and practice definitions.
The March 2021 file ends at R-2. Obtain the missing ORD Appendix A and
treated polygons. Project 1b bundles no-till and fertilizer-rate changes
as a rotation proxy. Neither project isolates an annual practice effect.
The $373,000 project estimate may include equipment.

For enrollment, seek deidentified field-year records of eligible, offered,
previously treated, new and renewed acres, dates, obligations, payments
and actual costs. Keep prior practices in the baseline.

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
