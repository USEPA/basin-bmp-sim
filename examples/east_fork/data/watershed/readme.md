# Watershed uncertainty inputs

## Cultivated EF-3

[The primary study](../../watershed/study_cultivated.yaml) uses
[cultivated.gpkg](cultivated.gpkg) for placement, pricing and evaluation.
Its 4,899 source units partition the original 2,563 modeled parcels.
The [geography](../../landscape/source.json) and [land preparation](../../tools/land.py)
ship with the example. Rebuild offline in a new directory from the repository root.

```bash
python -m examples.east_fork.tools.land --watershed outputs/ef3_inputs
```

This prepares five native study definitions including the primary case.
The [run guide](../../watershed/uncertainty.md) explains the comparisons.
Regeneration checks geometry, rates and relationships. GeoPackage metadata
and polygon ordering can vary with the GIS libraries.

### Source and practice area

1. Clip hosts to the domain in EPSG:32617. Keep the same 49,230.36 ha,
   38.03% of the mapped domain. Select hosts classified as cropland by the
   PLET input, including IDs 1 and 3. Trace class 82 cells on the 2024
   Annual NLCD grid and intersect them with those hosts. Dissolve by parent
   to avoid making every disconnected patch a separate offer.
2. On each selected host, retain the cultivated unit at its original ID and
   assign the remainder an ID offset by the maximum original ID (2,681).
   Keep every other host intact. The spatial layer records `parent_pid`
   and `cultivated`. The overlay uses a 10⁻⁶ m precision grid. Remnants
   smaller than 0.001 m² stay with the crop unit. Both parts inherit the
   original outlet and immediate downstream reference. There are 4,814 links.
   Unit delivery applies throughout. These inherited links only preserve
   accounting for field practices. Delineate actual contributing areas before
   using the layer for downstream interception.
3. Of 2,435 cultivated units totaling 40,418.34 ha, 2,428 exceed or equal
   900 m², the area of one nominal raster cell. Offer only those 40,418.22 ha.
   This resolution screen is provisional. It gives no evidence about minimum
   contract size or operability. Forty-five cultivated units are below one
   hectare, including the seven screened out. Review boundaries, land use,
   equipment access, existing practice and willingness before targeting farms.
4. Draw uniformly among eligible units. Use the full selected **crop unit**
   for both application and gross cost. Unselected units, the seven tiny
   crop fragments and 8,812.02 ha of other land remain background sources.
   The remainder still carries the same provisional background rate distribution.
   This preserves expected source mass at a given common rate. Assigning split
   units distinct IDs allows separate local draws, so individual maps can
   differ from the historical unsplit maps.

### Rates and model scope

Use the three [fixed reference rates](../../statistical/deterministic/parcels.gpkg)
as **means** to match the Fivemile convention. Multiply every quantile
by fixed rate divided by integrated historical mean. Integration uses
the exact area under the piecewise linear quantile curve, including tails.
All rates describe annual source export in kg/ha/yr at unit delivery, across
the specified pathways, under an assumed background management state.
They are illustrative inputs with no assigned observation period. Local
calibration and verification of untreated rates are still needed.

| Pollutant | Historical median | Historical mean | Cultivated mean and fixed control |
|---|---:|---:|---:|
| TN | 25 | 34.5 | 25 |
| TP | 1.3 | 2.8325 | 1.3 |
| TSS | 250 | 508.75 | 250 |

Each unit inherits the original host’s rate group. HUC sharing, pathway
partition, response and failure settings follow the historical model below.
For calibration, stratify source rates by cover and management. Match the
measured routes and periods, then reserve whole sites or years for testing.
The [four managed Ohio sites](../../empirical/loads/readme.md) averaged
11.35 TN and 0.825 TP kg/ha/yr in surface runoff. Compare those with
the assumed surface component of 7.5 TN and 0.39 TP. Their contouring
and rye treatments limit transfer. The [tile record](../../empirical/loads/pathways.md)
cannot identify a deep flux or complete that source distribution.

### Existing use on the cultivated footprint

The regenerated package adds two optional eligibility tables. The [access
comparison](../../watershed/uncertainty.md#existing-practice-and-enrollment)
uses base seed 42, inventory IDs 1–3 and the primary study's 300 mixed
placements. A new plan draws uniformly among units with a remaining
eligible pair and then uniformly among the remaining practices there.

For each eligible unit and practice, hash the UTF-8 string
`watershed-v1/{cps}/{pid}` using SHA-256. Use decimal practice and unit
IDs. Divide the first eight bytes interpreted as an unsigned big-endian
integer by 2^64. An entry below the specified exclusion fraction removes
that practice from the unit for all inventories. These masks are held
fixed. They represent a scenario about availability, with no claim
that regional acreage fractions identify prior use on individual fields.

- `eligible_after_prior` uses the [2022 six-county totals](../../landscape/county_practices.csv).
  The 329 fraction is 338,061 / 565,251 and the 340 fraction is 39,576 / 565,251.
  All 590 pairs remain available because these census columns offer no
  corresponding measure of nutrient management.
- `eligible_prior_590` keeps those exact 329 and 340 masks and also
  removes 590 on draws below 0.5. The additional half-availability case
  tests sensitivity to a missing prior-use screen. It is a hypothetical
  contrast with no assigned probability or estimated prevalence.

## Historical whole-host controls

The following inputs preserve the whole-host sampling frame. These
[companion experiments](../../watershed/uncertainty.md) retain the
original parcel geometry and outlet.

### Eligibility and cost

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
[price scenario](../../tools/rates.py) before pricing each placement. The
[shared increase](../../practices/costs.md#reprice-the-same-treatment)
has no probability attached. Report gross cost for one crop cycle. Fivemile
uses a different public payment basis.

### Persistent scientific inputs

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
