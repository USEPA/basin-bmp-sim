# Watershed uncertainty inputs

The main study charges only mapped cropland while keeping all
represented land in the pollutant budget. Historical controls treat
and price whole parcels. Both use the same total source area.

## Cultivated EF-3

[EF-3](../../watershed/study_cultivated.yaml) uses [cultivated.gpkg](cultivated.gpkg)
for placement, pricing and evaluation. Rebuild its 4,899 units offline
from the repository root using the bundled [geography](../../landscape/source.json)
and [land preparation code](../../tools/land.py). Choose a new directory.

```bash
python -m examples.east_fork.tools.land --watershed outputs/ef3_inputs
```

The command builds [five studies](../../watershed/uncertainty.md) and
checks geometry, rates and relationships. GIS libraries can change polygon
ordering and file metadata.

### Source and practice area

1. Clip 2,563 parcels to 49,230.36 ha in EPSG:32617 (38.03% of East Fork).
   Intersect the 2,435 PLET cropland parcels, including IDs 1 and 3,
   with 2024 Annual NLCD class 82. Combine disconnected patches on each
   parcel to make one cultivated unit.
2. Keep the parcel ID on cropland and add 2,681 (maximum original ID)
   for any remainder. Other parcels stay intact. `parent_pid` and
   `cultivated` record the split. Use a 10⁻⁶ m grid and merge remnants
   below 0.001 m² with the crop unit. Both parts inherit the same outlet
   and downstream reference (4,814 links total). Unit delivery assumes
   all export arrives. Delineate actual contributing areas before modeling
   downstream interception.
3. Of 40,418.34 cultivated hectares, 40,418.22 on 2,428 units meet the
   900 m² minimum (one nominal raster cell). This is a resolution screen.
   Forty-five units are below one hectare, including the seven excluded.
   Check access, management, willingness and contract limits locally.
4. Sample uniformly and charge for the full cultivated unit. Unselected
   units, the seven small fragments and 8,812.02 ha of other land retain
   the same background rate distribution. Splitting preserves expected
   total mass at common rates. Separate local draws can change a map.

### Rates and model scope

As in Fivemile, use the [fixed reference rates](../../statistical/deterministic/parcels.gpkg)
as means. Scale each historical quantile by the fixed rate divided by
the historical mean (area under the piecewise linear curve including
tails). Rates are assumed annual exports of total nitrogen (TN), total phosphorus
(TP) and total suspended solids (TSS) across all pathways in kg/ha/yr. They have no observed reference period.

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

The optional [access comparison](../../watershed/uncertainty.md#existing-practice-and-enrollment)
regenerates 300 mixed placements per plan (seed 42, IDs 1–3). Draw
uniformly among units with any practice available, then among those
practices. Freeze eligibility across plans using the rule below.

For each unit and practice, hash UTF-8 `watershed-v1/{cps}/{pid}`
with SHA-256 using decimal IDs. Convert the first eight bytes to an
unsigned big-endian integer and divide by 2^64. Remove a pair when
the value falls below the exclusion fraction.

- `eligible_after_prior` uses [2022 six-county totals](../../landscape/county_practices.csv).
  Exclude no-till (329) at 338,061 / 565,251 and cover crops (340) at
  39,576 / 565,251. Keep nutrient management (590) available for lack
  of a comparable census measure.
- `eligible_prior_590` keeps those masks and excludes 590 below 0.5.
  This hypothetical fraction tests a missing input. None of these
  fractions measures prior use on individual fields.

## Historical whole-host controls

### Eligibility and cost

[Fields](fields.gpkg) preserves the [stochastic parcel geometry](../../statistical/stochastic/parcels.gpkg)
and outlet. The [original eligibility](../../eligibility.md) covers
2,433 crop-dominant parcels. Draw uniformly among parcels, then among
eligible practices. Multiple placements can share a parcel. Count
unique land once but price the whole parcel for each practice.

| Eligible pairs by practice | 329 | 340 | 590 |
|---|---:|---:|---:|
| `field_eligibility_mixed` | 2,433 | 2,433 | 2,433 |
| `eligible_after_prior` | 957 | 2,272 | 2,433 |
| `eligible_participants` | 501 | 1,149 | 1,234 |

These [companion experiments](../../watershed/uncertainty.md) use the
same hash and [acreage fractions](../../landscape/county_practices.csv)
as the cultivated screen. See the [Fivemile design](../../fivemile/pilot/readme.md#d24-and-d26--how-a-plan-is-built).
For `eligible_participants`, keep all remaining practices on a parcel
only if the draw for `watershed-v1/participate/{pid}` is below 0.5.
This hypothetical participation rule changes access to new placements.
It leaves baseline loads unchanged.

[Gross cost](../../statistical/stochastic/bmp_cost.csv) uses FY 2025 Ohio
rates per hectare for one crop cycle. The [price scenario](../../tools/rates.py)
multiplies each rate by 1.10 before pricing placements. This
[shared increase](../../practices/costs.md#reprice-the-same-treatment)
has no assigned probability. Fivemile uses public payments.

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
- **Exposure.** Both EF-3 designs apply 590 shallow TP efficiency to
  [susceptible mass](../../../../docs/bundled_models/bmp_exposure.md).
  Susceptibility is zero 20% of the time. Otherwise the beta mean is
  0.625 with concentration 12, giving an overall mean of 0.50. Using
  this multiplier with whole-field efficiency could double count the
  limitation. The [waterway example](../../science/waterway/readme.md)
  treats hydraulic bypass separately.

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
