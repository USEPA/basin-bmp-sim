# How much land could receive new cover crops in Fivemile Creek?

The current evidence leaves both historical acreage requests **unresolved**.
The control parcels include 4,164.83 ha of mapped cultivated crops in Fivemile
that pass the control host rule. We still need the project's priority boundary,
field suitability and prior management to identify any of that land as
available for new cover crops. Zero hectares confirmed means evidence is
missing. Actual capacity could be greater than zero.

Run from the repository root after [installation](../../../readme.md#install).
Choose a new output directory each time. The calculations use local files.
For the narrower crop-unit and tile screens, see the [pilot design](../fivemile/pilot/land.md)
and [workflows](../research/workflows.md).

```bash
python -m examples.east_fork.tools.land outputs/east_fork_landscape
python -m pytest examples/east_fork/tests/test_land.py
```

Start with `historical_targets.csv`. Open `landscape.gpkg`
in a GIS to inspect the boundaries, parcel intersections, outlet, crop masks
and review results. Import both HUC columns in the CSVs as **text** to keep
the leading zero. This analysis reads the [control studies](../readme.md)
without changing their placements, source areas or simulated loads.

## From a parcel to the area under consideration

The following steps narrow the area in HUC12 `050902021102`. Each step uses
the previous footprint. The last two are **alternative crop screens**.
The primary review uses the broader cultivated area so that an assumption
about crop choice cannot silently remove other potentially suitable crops.

| Fivemile footprint | Hectares | What the area tells us |
|---|---:|---|
| Subwatershed inside the study boundary | 11,033.69 | Reference area for coverage |
| Intersection with modeled source parcels | 5,117.14 | 326 parcels touch this HUC with positive area |
| Pieces of parcels passing the control cover crop rule | 5,021.71 | 317 hosts including uncropped portions |
| Cultivated pixels on those pieces | 4,164.83 | 314 hosts with some mapped crop area |
| Also mapped as corn or soybeans in 2024 | 3,792.10 | A narrower annual row crop case |
| Also mapped as either crop in 2022 and 2023 | 3,635.75 | A sensitivity to repeated row cropping |

For example, parcel 2393 contributes 68.18 ha inside Fivemile. The mapped
cultivated area is 62.74 ha. The three-year corn or soybean screen leaves
57.55 ha. None of these numbers identifies a field edge or proves that
the farmer could plant a new cover crop. Inspect `fivemile_fields.csv`
by `pid` for the same calculation on every host, including zeros.

## D03 and D09 · What the project actually requested

The [March 2021 Fivemile plan](https://dam.assets.ohio.gov/image/upload/epa.ohio.gov/Portals/35/nps/Approved%209-Element%20Plans/FivemileCreek-EastForkLittleMiami.pdf)
(S01, §3.2.1 and Figure 3-5) includes about 15,360 agricultural acres in
Critical Area 1 across the HUC. Project 1a (pp. 4-5 to 4-6) emphasizes
land beside watercourses in upper Fivemile and Pleasant Run, with a focus
on field edges. Using the entire HUC or drawing an arbitrary stream buffer
would change the project. The `fivemile_crop` layer shows the broader search area.
The historical project boundary remains to be verified.

| Purpose | Acres | Hectares | Interpretation |
|---|---:|---:|---|
| Approximate priority area | 1,363 | 551.59 | Project description |
| Area used for modeled reductions | 1,400 | 566.56 | SWAT comparison in footnote a |

Multiply acres by 0.40468564224. Compare each request against unique
hectares independently. Repeated treatment over five years can accumulate
hectare-years without enlarging the footprint. Keep modeled reductions with
their original acreage as in the [worked comparison](../evidence/readme.md).

### Supply verified priority and management polygons

For an additional cover crop review (CPS 340), prepare a GeoPackage with
two nonempty polygon layers and a defined CRS. Use a common reference period
and retain the supporting records. Every row needs a nonblank text `source`
giving a dated source and locator. The script can check the fields and geometry.
The reviewer must check the evidence, dates and practice definition.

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

The [review code](../tools/land.py) clips to the cultivated
candidate mask first. The `cover_review` layer separates land outside the
priority area. Inside, exclusion overrides existing treatment, which overrides
availability. Repeated polygons count once. Shared review edges use a
10⁻⁸ m grid during clipping to prevent tiny numerical gaps at coincident
boundaries. This grid describes computation only. Uncovered pieces remain unknown.
Without a review file, the entire candidate mask stays unknown. The review
file hash in `historical_targets.csv` identifies the evidence used.

- The lower bound counts verified available area. The upper bound adds
  unknown area. Both omit existing, excluded and out-of-priority land.
- For request R the minimum shortfall is the greater of zero and R minus
  the upper bound. The maximum uses the lower bound instead.
- `insufficient` means even the upper bound falls short. `sufficient_area_only`
  means verified area meets the request. All other cases are `unresolved`.
  These are bounds within the chosen map, before willingness, budget,
  installation and realized performance enter the comparison.

### How much could prior management matter?

[Ohio EPA's preliminary modeling report](https://dam.assets.ohio.gov/image/upload/epa.ohio.gov/Portals/35/tmdl/EastForkLMR_PMR_Final.pdf)
(S02, Table 21, Fivemile) lists 10,174 cover crop acres and 7,274.3 nutrient
management acres under EQIP. The table labels FY 2018–2022 while nearby
text refers to four fiscal years. Repeated contracts and locations are
unresolved. Subtracting all of those acres from today's map could count a
field several times. Annualizing them would also require resolving the period.

The [2022 Census of Agriculture, Ohio Table 41](https://www.nass.usda.gov/sites/default/files/publications/agcensus/2022/Full_Report/Volume_1,_Chapter_2_County_Level/Ohio/st39_2_041_044.pdf)
(S15) supports geographic sensitivity cases. [County inputs](county_practices.csv)
give the printed pages and acres for the six counties listed by Ohio EPA
(S03). For each county and for all six pooled, divide reported cover crop
acres excluding CRP or no-till acres by the sum of no-till, reduced and
conventional tillage acres. This denominator represents land reporting
tillage practices and can differ from total cropland. The pooled case uses
total acres, so small counties do not have the same weight as large ones.

The pooled cover crop ratio is 39,576 / 565,251, or 7.00%. Applied to the
4,164.83 ha crop screen, it would put 291.60 ha in existing cover crops.
Individual county ratios give 82.72 to 483.08 ha. These are hypothetical
transfers across places and years. They supply neither a confidence interval
nor field assignments. The separate no-till case uses 338,061 / 565,251.
Cover cropping can coexist with no-till, so never add their shares.
The Census categories cannot establish compliance with a conservation
practice standard. There is no corresponding estimate here for nutrient
management. `adoption_sensitivity.csv` stays separate from review bounds to
avoid subtracting prior management twice.

## D05–D07 · What the outlet and HUC totals cover

The [landscape script](../tools/land.py) uses
[deterministic PLET/RUSLE inputs](../plet_rusle/deterministic) as the
spatial reference. The [baseline inventory](../evidence/baseline_files.csv)
identifies the exact files. `domain.gpkg`, `huc_parameters.gpkg` and
`parcels.gpkg` define the polygons. All overlays use WGS 84 / UTM zone 17N
(EPSG:32617). Divide square metres by 10,000 for hectares. These map areas
depend on the projection and precision of the source boundaries.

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

Use the [source guide](../evidence/source_guide.csv) and [extract metadata](source.json)
for editions and URLs. The [decision register](../evidence/decision_register.csv)
keeps applicability under review. No random draws are used. Compare the
alternative maps and county cases separately as evidence of sensitivity to
incomplete knowledge. They have no assigned probabilities.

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
