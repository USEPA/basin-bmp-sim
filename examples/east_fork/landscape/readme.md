# How much land could receive new cover crops in Fivemile Creek?

Of 4,164.83 ha of cultivated land passing the Fivemile cover crop rule,
**none has verified availability** for new enrollment. Both historical
area requests remain unresolved pending the project boundary, suitability
and prior management records. Actual capacity may exceed zero.

Run locally after [installation](../../../readme.md#install) from the
repository root with a fresh directory. See the [pilot](../fivemile/pilot/land.md)
and [workflows](../research/workflows.md) for crop and tile screens.

```bash
python -m examples.east_fork.tools.land outputs/east_fork_landscape
python -m pytest examples/east_fork/tests/test_land.py
```

Read `historical_targets.csv` for feasibility and inspect boundaries,
intersections, outlet and crop masks in `landscape.gpkg`. Import HUC
identifiers as **text** to preserve leading zeros. The analysis leaves
[control studies](../readme.md) unchanged.

## From a parcel to the area under consideration

For HUC12 `050902021102`, each row narrows the preceding area. Use all
cultivated pixels for the primary review. The last two screens test how
restricting crop type and persistence affects potential enrollment.

| Fivemile footprint | Hectares | What the area tells us |
|---|---:|---|
| Subwatershed inside the study boundary | 11,033.69 | Reference area for coverage |
| Intersection with modeled source parcels | 5,117.14 | 326 parcels touch this HUC with positive area |
| Pieces of parcels passing the control cover crop rule | 5,021.71 | 317 hosts including uncropped portions |
| Cultivated pixels on those pieces | 4,164.83 | 314 hosts with some mapped crop area |
| Also mapped as corn or soybeans in 2024 | 3,792.10 | A narrower annual row crop case |
| Also mapped as either crop in 2022 and 2023 | 3,635.75 | A sensitivity to repeated row cropping |

Parcel 2393 contributes 68.18 ha inside Fivemile, 62.74 cultivated ha
and 57.55 ha passing the three-year screen. Check `fivemile_fields.csv`
by `pid`, including zeros. These areas cannot establish field edges or
additional practice eligibility.

## D03 and D09 · What the project actually requested

The [March 2021 Fivemile plan](https://dam.assets.ohio.gov/image/upload/epa.ohio.gov/Portals/35/nps/Approved%209-Element%20Plans/FivemileCreek-EastForkLittleMiami.pdf)
(S01, §3.2.1 and Figure 3-5) includes about 15,360 agricultural acres
in Critical Area 1. Project 1a (pp. 4-5 to 4-6) prioritizes field edges
along waterways in upper Fivemile and Pleasant Run. The `fivemile_crop`
layer shows the broader search area. Neither the whole HUC nor an
arbitrary stream buffer establishes the priority boundary.

| Purpose | Acres | Hectares | Interpretation |
|---|---:|---:|---|
| Approximate priority area | 1,363 | 551.59 | Project description |
| Area used for modeled reductions | 1,400 | 566.56 | SWAT comparison in footnote a |

Multiply acres by 0.40468564224. Compare each request against unique
hectares independently. Repeated treatment over five years can accumulate
hectare-years without enlarging the footprint. Keep modeled reductions with
their original acreage as in the [worked comparison](../evidence/readme.md).

### Supply verified priority and management polygons

For CPS 340 supply two nonempty polygon layers in a GeoPackage with a
defined CRS. Each row needs a text `source` naming a dated record and
locator. The reviewer verifies evidence, practice definition and matching
dates. The script checks attributes and geometry.

| Layer | Meaning and required attributes beyond geometry and source |
|---|---|
| `priority` | Union of verified priority polygons, including any applicable edge limits |
| `management` | `status` must be `excluded`, `existing` or `available` |

Use `excluded` for constraints such as unsuitable land, `existing` for prior
cover cropping and `available` only for land verified suitable **and** free
of existing cover crops. Leave uncertain places unmapped. Keep sensitive
field records outside the distributed example.

```bash
python -m examples.east_fork.tools.land outputs/east_fork_review --review review.gpkg
```

The [review](../tools/land.py) clips to the cultivated mask and separates
out-of-priority land in `cover_review`. Inside, exclusion overrides prior
treatment, which overrides availability. Overlaps count once. A 10⁻⁸ m
clipping grid avoids numerical gaps. Uncovered pieces remain unknown,
including the entire mask without a review file. `historical_targets.csv`
records the file hash.

- Lower bound = verified available hectares. Upper bound adds unknown
  hectares. Both omit existing, excluded and out-of-priority land.
- Minimum shortfall = max(0, request − upper bound). Use the lower
  bound for maximum shortfall.
- `insufficient` means the upper bound falls short. `sufficient_area_only`
  means the lower bound meets the request. Otherwise the result is
  `unresolved`. These bounds precede willingness, funding and performance.

### How much could prior management matter?

[Ohio EPA's preliminary modeling report](https://dam.assets.ohio.gov/image/upload/epa.ohio.gov/Portals/35/tmdl/EastForkLMR_PMR_Final.pdf)
(S02, Table 21) lists 10,174 EQIP cover crop acres and 7,274.3 nutrient
management acres in Fivemile. The table says FY 2018–2022 but the text
says four years. Verify dates, locations and repeat contracts before
annualizing or subtracting acreage.

The [2022 Census of Agriculture, Ohio Table 41](https://www.nass.usda.gov/sites/default/files/publications/agcensus/2022/Full_Report/Volume_1,_Chapter_2_County_Level/Ohio/st39_2_041_044.pdf)
(S15) and [county inputs](county_practices.csv) give practice acres
for six counties (S03). Divide cover crop acres excluding CRP, or no-till
acres, by the sum of no-till, reduced and conventional tillage acres.
This denominator covers land reporting tillage. Pool acres before division.

- **Cover crops.** 39,576 / 565,251 = 7.00%, equivalent to 291.60 ha
  on the 4,164.83 ha screen. County ratios imply 82.72–483.08 ha.
- **No-till.** 338,061 / 565,251. Shares can overlap with cover crops.
  No corresponding nutrient management estimate is available.

These transfers across places and years establish neither confidence
intervals, field assignments nor compliance. Keep `adoption_sensitivity.csv`
separate from the review to avoid subtracting prior use twice.

## D05–D07 · What the outlet and HUC totals cover

The [landscape script](../tools/land.py) uses [deterministic PLET/RUSLE](../plet_rusle/deterministic)
polygons from `domain.gpkg`, `huc_parameters.gpkg` and `parcels.gpkg`
in the [baseline inventory](../evidence/baseline_files.csv). Overlay
in WGS 84 / UTM zone 17N (EPSG:32617) and divide m² by 10,000 for hectares.
Projection and source precision affect results.

- `huc12.csv` accounts for the 129,457.25 ha domain in 18 subwatersheds.
  Source parcels cover 49,230.36 ha. The remaining 80,226.89 ha include
  11,647.83 ha mapped as cultivated and 1,283.82 ha of open water.
  The residual combines all other classes. Missing source terms remain
  unquantified. Do not scale simulated loads by inverse coverage.
- The [workbook](../plet_rusle/reference/EastFork_plet_inputs.xlsx), sheet
  `1. Watershed Land Use`, reports 306,361.33 total acres. Its total falls
  5,477.22 ha below the mapped domain. The HUC `areaacres` attributes fall
  110.61 ha below it. The two difference columns subtract mapped area from
  each alternative. Workbook differences vary in sign, including −1,810.71 ha
  at Poplar Creek and +527.20 ha at Todd Run. Check boundaries, land categories
  and vintages before transferring rates. The [EF-4 area comparison](../delivery.md#compare-two-huc-area-sources)
  changes just the denominator used for sediment delivery. It preserves
  the source hectares and avoids silently adjusting the workbook inputs.
- `parcel_huc.csv` retains 2,934 positive intersections for 2,563 parcels.
  Of these parcels, 359 cross boundaries. Assigning whole parcels to their
  dominant HUC shifts 2,274.43 ha out of the other HUCs. The stored
  `assigned_fraction` always describes the dominant assignment. Each row's
  `host_fraction` uses the parcel clipped to the domain. Sum `source_ha`
  to count the pieces. The script retains even sub-square-metre pieces.
  It checks HUC gaps, overlaps and totals within 1 m², and parcel closure
  within 0.0001 m². These are numerical tolerances for the overlay.
- All hosts link to outlet 1 in `parcel_outlets`. The stored point from
  `outlets.gpkg` lies in Salt Run (050902021305), 16.00 km in a straight line
  from the nearest Fivemile boundary. The point and HUC membership do not
  verify flow paths, travel distance or the drainage area of a monitoring
  station. Retain the [delivery limitations](../delivery.md).

## D08 · Reproduce the land-cover screens

See the [source guide](../evidence/source_guide.csv), [extract metadata](source.json)
and [decision register](../evidence/decision_register.csv). Map and
county alternatives are deterministic sensitivities without probabilities.

1. The [control rule](../eligibility.md) leaves 2,433 hosts eligible for
   CPS 340. The script reads `field_eligibility_cover` and intersects each
   eligible piece with 2024 USGS Annual NLCD Collection 1.1 (S29).
   [Class 82](https://www.mrlc.gov/data/legends/annual-nlcd-land-cover-legend)
   includes cultivated annual and woody crops. Class 11 is open water (S30).
   Of 48,017.37 eligible host hectares, 40,405.05 ha fall in class 82.
   The other 7,612.32 ha fall outside this crop screen. Pixel labels can
   be wrong at field margins. The historical dominant labels remain fixed.
2. Inside Fivemile, intersect the result with the USDA NASS Cropland Data
   Layer (CDL, S14 and S31). Use the [NASS class lists](https://www.nass.usda.gov/Research_and_Science/Cropland/metadata/metadata_Crop-Frequency-Layers-2024_FGDC-STD-001-1998.htm)
   (S32) for corn (1, 225, 226, 228, 237, 241) and soybeans (5, 26, 239,
   240, 241, 254). Count a double crop once. Require either crop in 2024
   for the first case and in each of 2022–2024 for the second. This tests
   persistence of either crop, without requiring alternation or implying a
   known rotation. The two remotely sensed products can share errors.
3. To recover the extracts, use the recorded S29 TIFF request with the
   native 30 m grid and no rendering. For CDL, select the year and
   `crop_type` array in the pinned [Source Cooperative mirror](https://source.coop/chill/usda-cropland-data-layer/README.md)
   (Colin Hill, S31). Slice the native grid at the recorded outer bounds
   (west, south, east, north). The 2022 and 2023 cells are 30 m, the 2024
   cells 10 m. Each older cell covers nine smaller grid locations with the
   same label. This preserves the original footprint and information content.
   The script traces pixel edges before projection and measures partial
   intersections. It checks file SHA-256 on every run. For re-encoded TIFFs
   compare spatial metadata and the row-major band 1 byte hash separately.
   The upstream archive hashes come from mirror metadata.
