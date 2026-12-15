# Which land enters the Fivemile pilot?

The [spatial calculation](../../../scripts/east_fork_pilot_land.py) finds
**309 candidate units covering 3,635.75 ha** in Fivemile Creek, Ohio
(HUC12 050902021102). A common pool lets us test how the order of offers
changes the area reached. The pool assumes eligibility for comparison.
Prior practices, willingness to participate and field access remain unknown.

| Successive screens inside Fivemile | Parents with positive area | Area (ha) |
|---|---:|---:|
| Any mapped source parcel | 326 | 5,117.14 |
| Eligible parent and 2024 cultivated cover | 314 | 4,164.83 |
| Also mapped as corn or soybean in each year from 2022 through 2024 | 309 | 3,635.75 |

The [landscape review](../landscape/readme.md) documents the larger
screens. Start with crop-dominant parents eligible for cover crops in
the control. Clip their actual footprint at the subwatershed boundary.
Of the 309 retained parents, 33 have their largest overlap in another
subwatershed. Assigning entire parents by dominant HUC would omit their
Fivemile portions and include other parcels' land outside the pilot.

Inside the boundary, use 2024 Annual NLCD class 82 and the three USDA
Cropland Data Layer masks (S14, S29–S32 in the
[source guide](../evidence/source_guide.csv)). Either crop may occur
in any of the three years. Requiring repeated detections screens out
intermittent classifications and may exclude genuine rotations with
other crops. It cannot confirm corn–soybean alternation, cover crop
management or tillage. The raster products may share errors.

## What the drainage overlay means

Intersect the **same three-year footprint** with the
[2017 AgTile-US screen](../transport/readme.md) (S42–S43).
The overlap is **399.44 ha**, or **10.99%** of the pilot crop area.
The earlier 437.50 ha result used all 2024 cultivated land on eligible
hosts before the three-year screen. Preserving exact intersections
avoids applying that broader percentage uniformly to each unit.

Use the overlap area or fraction to describe mapped exposure. Even a
tiny intersection counts as positive. The 253 units with any overlap
contain 3,301.40 ha of crops, far more than the 399.44 ha flagged
within them. Assigning a whole unit to drainage after one positive
intersection would inflate the apparent exposure. Tile locations,
hydrologic connections and nutrient losses remain unverified.
[AgTile-US v1](https://doi.org/10.6084/m9.figshare.11825742.v1) by
Valayamkunnath et al. (2020) is licensed under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
The calculation projects and intersects the
[regional extract](../transport/source.json) and sums hectares by parent.

## How to count offers

Each parent receives one unit, combining all of its retained pieces.
Of these units, 147 have multipart geometry. Three are smaller
than the area of one 30 m pixel and together cover 0.10 ha. Keeping
every positive piece avoids imposing an undocumented minimum field
size. A uniform draw gives these small units the same initial chance
as a large one. Confirm workable boundaries and minimum contract sizes
before transferring that rule to a real enrollment program.

The output is sorted by numeric parent ID. The `crop_ha` and
`tile_crop_ha` columns measure areas in WGS 84 / UTM zone 17N
(EPSG:32617), divided by 10,000 m²/ha. The calculation reconciles
the pieces with each parent's combined area, the union with the sum of
units, and the drainage overlap before and after grouping. The
0.0001 m² tolerance covers numerical geometry differences only.
Count a selected unit's crop hectares once. Its tile hectares are
already included in that area.
