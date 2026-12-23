# Which land enters the Fivemile pilot?

The [spatial calculation](../../tools/land.py) finds
**309 candidate units covering 3,635.75 ha** in Fivemile Creek, Ohio
(HUC12 050902021102). A common pool lets us test how the order of offers
changes the area reached. The pool assumes eligibility for comparison.
Prior practices, willingness to participate and field access remain unknown.

| Successive screens inside Fivemile | Parents with positive area | Area (ha) |
|---|---:|---:|
| Any mapped source parcel | 326 | 5,117.14 |
| Eligible parent and 2024 cultivated cover | 314 | 4,164.83 |
| Also mapped as corn or soybean in each year from 2022 through 2024 | 309 | 3,635.75 |

Clip crop-dominant parents eligible for cover crops in the
[control](../../landscape/readme.md) to Fivemile. Assigning whole parents
by dominant HUC would omit portions of 33 retained units and include land
outside Fivemile.

Intersect 2024 Annual NLCD class 82 with three annual USDA Cropland Data
Layer masks ([S14, S29–S32](../../evidence/source_guide.csv)). Each year
may show either crop. This excludes some real rotations with other crops.
The products may share errors and cannot establish crop alternation,
cover crops or tillage.

## What the drainage overlay means

Intersect the three-year crop footprint with the [2017 AgTile-US
screen](../../transport/readme.md) (S42–S43). **399.44 ha (10.99%)**
overlap mapped drainage. The 253 units with any overlap contain
3,301.40 ha of crops. Counting every hectare on those units would
overstate mapped exposure. Tile locations, connections and nutrient
losses remain unverified.

[AgTile-US v1](https://doi.org/10.6084/m9.figshare.11825742.v1) by
Valayamkunnath et al. (2020) is licensed under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
The calculation projects and intersects the
[regional extract](../../transport/source.json) and sums hectares by parent.

## How to count offers

Combine all retained pieces of a parent into one unit. Of 309 units,
147 are multipart and 17 cover less than 1 ha (5.78 ha combined).
Three cover less than one 30 m pixel each and total 0.10 ha. ID 1534
covers just 14.3 m². Each has the same initial chance as a large field
in the uniform [offer pool](../../equal_budget/parcels.gpkg).

To test a minimum size, exclude small units only from offers. Keep their
loads, recalculate weights, then repeat enrollment and costing. Confirm
workable boundaries and contract sizes before local use.

The output is sorted by numeric parent ID. The `crop_ha` and
`tile_crop_ha` columns measure areas in WGS 84 / UTM zone 17N
(EPSG:32617), divided by 10,000 m²/ha. The calculation reconciles
the pieces with each parent's combined area, the union with the sum of
units, and the drainage overlap before and after grouping. The
0.0001 m² tolerance covers numerical geometry differences only.
Count a selected unit's crop hectares once. Its tile hectares are
already included in that area.

## Spatial sharing among crop units

Nearby units can share high or low exports. Compare the same enrolled
land, prices, responses, pathways and marginal rate curves while changing
which units share a loading rate.

| Parcel input | Assumption |
|---|---|
| `parcels_stochastic.gpkg` | Each unit draws its own rate from the common curve. |
| `parcels_neighborhood.gpkg` | Each unit takes its grid cell's draw with probability 0.7 and its own draw otherwise. |
| `parcels_regional.gpkg` | Every unit takes the same regional draw for a given pollutant and map. |

The [builder](../../tools/land.py) assigns whole-unit centroids to 1 km
squares by dividing UTM easting and northing in metres by 1,000 and
rounding down. Boundary points go east or north. Of 118 occupied squares,
28 hold a single unit. The maximum is seven. See `inputs/neighborhoods.csv`
from the [pilot](../../research/workflows.md). A centroid can lie outside
a multipart footprint. Neighbors across a boundary share no draw.

The [model](../../../../docs/bundled_models/persistent_landscapes.md)
draws by pollutant and map seed. Two units in one cell share the group
draw with probability 0.7² = 0.49. This equals their theoretical rate
correlation across maps for a common nonconstant curve. Inputs are
illustrative. Identical rates give different masses on unequal areas.

Compare plan spread and winners **within each map**. Each map persists
across plans, but changing the sharing rule can change regional mass.
A fixed-total redistribution test would require a separate design.
