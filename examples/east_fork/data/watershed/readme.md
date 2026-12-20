# Watershed uncertainty inputs

The [four experiments](../../watershed/uncertainty.md) use the same
parcel geometry and outlet. All necessary data ship with the example.
The two GeoPackages are study inputs derived from the portable controls.
The original files stay unchanged.

## Eligibility and cost

[Fields](fields.gpkg) starts from the [stochastic parcel package](../../statistical/stochastic/parcels.gpkg).
The [original eligibility](../../eligibility.md) allows no-till (329),
cover crops (340) and nutrient management (590) on 2,433 crop-dominant
hosts. The generator selects a host with uniform relative weights, then
selects an eligible practice with equal weights. Different practices can
share a field. Count placements separately from unique fields. Full-host
area may exceed cropped area.

| Eligible pairs by practice | 329 | 340 | 590 |
|---|---:|---:|---:|
| `field_eligibility_mixed` | 2,433 | 2,433 | 2,433 |
| `eligible_after_prior` | 957 | 2,272 | 2,433 |
| `eligible_participants` | 501 | 1,149 | 1,234 |

The [six-county inputs](../../landscape/county_practices.csv) and
[Fivemile prior-use design](../../fivemile/pilot/readme.md#d24-and-d26--how-a-plan-is-built)
supply acreage proxies. Divide no-till acres (338,061) or cover crop acres
(39,576) by total reported tillage acres (565,251). Use these fractions as
illustrative exclusion probabilities for 329 and 340. Retain 590 because
the table lacks a comparable proxy. The second screen gives each host a
hypothetical 50% chance of participating across all its remaining practices.
The masks change access to new placements only. They leave background
loads and existing management effects unchanged.

To reproduce each fixed screen, hash the UTF-8 string
`watershed-v1/{label}/{pid}` with SHA-256. Use the decimal parcel ID and
label `329`, `340` or `participate`. Interpret the first eight bytes as an
unsigned big-endian integer and divide by 2^64. Exclude a prior-use pair
when its draw is below its acreage proxy. Keep a willing host when its
participation draw is below 0.5. The screens are single scenarios, held
fixed across all three inventory IDs. Neither census acreage nor uniform
selection weights establish farm-specific adoption probabilities.

[Gross cost](../../statistical/stochastic/bmp_cost.csv) uses the FY 2025
Ohio benchmark per hectare. Multiply the three field rates by 1.10 for the
[price scenario](gross_plus_10.csv) before pricing each placement. The
[shared increase](../../practices/costs.md#reprice-the-same-treatment)
has no probability attached. Report gross cost for one crop cycle. Fivemile
uses a different public payment basis.

## Persistent scientific inputs

- **Loading and spatial dependence.** For each pollutant copy its original
  wildcard curve into one `input_pollutant_load_rate` row per parcel.
  Set `sample_group` to the dominant HUC12, a colon and the pollutant.
  The 7,689 rows form 54 groups. A parcel takes the shared rate with
  probability 0.7 and a local rate otherwise. Two parcels in one group
  both use the shared draw with probability 0.49. The [group design](../../../../docs/bundled_models/persistent_landscapes.md)
  preserves the original marginal curves. HUC assignment is categorical
  and 143 parcels have less than 75% overlap with their assigned HUC.
- **Transport.** The [variable formulation](../../watershed/formulation_variable.yaml)
  uses the [Fivemile sensitivity settings](../../equal_budget/formulation.yaml)
  for TN and TP. A surface draw and a conditional shallow draw each use
  beta concentration 8. Expected surface, shallow and deep fractions are
  0.30, 0.40 and 0.30. The [partition](../../../../docs/bundled_models/pathway_uncertainty.md)
  conserves each parcel's total. TSS stays on the surface.
- **Exposure.** For this sensitivity only, interpret the 590 shallow TP
  efficiency as conditional on susceptible mass. The [exposure rule](../../../../docs/bundled_models/bmp_exposure.md)
  gives a 20% chance of zero susceptibility. Otherwise the fraction has
  mean 0.625 and beta concentration 12, giving an overall mean of 0.50.
  Applying that multiplier to an observed whole-field efficiency could
  count the same limitation twice. For hydraulic bypass at a receiving
  practice see the separate [waterway example](../../science/waterway/readme.md).
- **Performance and failure.** The [crossed experiment](../../watershed/evaluation_combined.yaml)
  holds rates, pathways and susceptibility fixed for each map. Both maps
  use the same two [efficiency profiles](../../statistical/stochastic/bmp_efficiency.csv)
  and paired draws of failure probability from a uniform 0.05–0.25 range.
  Each profile shares practice response across installations. Each repeat
  samples individual failures. A failed placement retains 25% of its
  sampled effect. These are illustrative long-term conditions, not years
  of weather data.

## Delivery and formulation

[Delivery](delivery.gpkg) starts from the [fixed PLET/RUSLE parcels](../../plet_rusle/deterministic/parcels.gpkg).
Add one `input_sediment_delivery_ratio` override for each of 2,539
nonurban parcels. Use the assigned HUC's workbook area and the
[PLET area relation](../../delivery.md#transport-boundary) for all 18
HUCs. The 24 urban parcels retain the unit fallback. Ratios range from
0.12455 to 0.16300. Apply each ratio once to sheet and rill erosion and
its associated nutrients. Field-to-stream and stream-to-outlet coefficients
stay at one. This sensitivity does not represent reservoir routing.
