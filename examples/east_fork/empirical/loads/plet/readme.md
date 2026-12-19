# EF-4 | Checking the PLET inputs and the cover crop comparison

**The assumed treatment response changes the nitrogen comparison.** The same
20 cover crop placements avoid 3,540 kg TN/yr under the statistical
control and 1,208 under PLET with unit delivery. The statistical control
credits surface, shallow and deep loads. If we apply the PLET surface-only response to the
statistical loads, the statistical estimate drops to 590 kg TN/yr. In that comparison,
the assumed sediment delivery determines which estimate is larger.

## What stays fixed

All three [EF-4 studies](../../../watershed/uncertainty.md#ef-4--hold-the-cover-crop-plan-fixed)
use the same ordered inventory, 393.38627 ha, $81,460.17, and evaluation
seed `4073432155321773930`. Inventory SHA-256 is
`b3a1885ae162fbbb576aaa1c52be7bf2c17265f36ab481e83485998def6df7ef`.
The table gives annual mass avoided in kg. The row marked arithmetic
changes the response coefficients only and has no separate simulation.

| Source and delivery | Cover crop response | TN | TP | TSS |
|---|---|---:|---:|---:|
| Statistical, unit | Statistical | 3,540.48 | 89.50 | 59,007.94 |
| Statistical, unit | PLET surface only, arithmetic | 590.08 | 10.74 | 9,834.66 |
| PLET, unit | PLET surface only | 1,208.20 | 140.89 | 291,386.80 |
| PLET, HUC area | PLET surface only | 401.54 | 32.19 | 39,305.19 |

[EF-4 loads](ef4_loads.csv) gives the full balance for each pollutant at
outlet 1. Sum surface, subsurface and animal loads for the baseline. The
two `of_which` columns partition PLET surface mass. Blank component cells
mean that the statistical model supplies only the aggregate. The two
`covered` columns refer to enrolled land before treatment. None of the 20
hosts has a baseline animal contribution in these runs.

- The [statistical control](../../../statistical/deterministic/formulation.yaml)
  assigns 30%, 40% and 30% of each nutrient to surface, shallow and deep
  flow. Its [CPS 340 coefficients](../../../statistical/deterministic/bmp_efficiency.csv)
  give effective removal fractions of 0.36 TN and 0.175 TP. TSS is entirely
  surface borne and receives 0.60.
- For the last CSV column multiply covered surface mass by the
  [PLET CPS 340 fractions](../../../plet_rusle/deterministic/bmp_efficiency.csv)
  of 0.20 TN, 0.07 TP and 0.10 TSS. This arithmetic reproduces both PLET
  treatments. It makes the input to treatment comparable across cases.
  The PLET practice description limits the TP and sediment assumptions to
  high tillage. Host management and actual treatment contact remain unknown.

### At what delivery fraction does the TN comparison change?

On the enrolled land, PLET runoff chemistry contributes 1,378.80 kg TN/yr.
Eroded soil carries another 4,662.19 kg TN/yr before delivery losses.
With the same surface response on both load maps, the two estimates are
equal when `0.20 × (1,378.80 + 4,662.19 × d) = 590.08`. This gives an
erosion-weighted delivery fraction `d` of **33.71%**. The HUC-area case
passes 13.49% on these fields, while the unit case passes 100%. This
threshold is specific to these placements and fixed chemistry. It shows
why paired measures of erosion and delivery on enrolled land would help
interpret this comparison.

## Reconstruct the field sources

[Workbook crosswalk](workbook_crosswalk.csv) covers all 59 combinations
of assigned HUC12 and dominant cover present on 2,563 parcels. Import
`huc12` as text. Use the [retained workbook](../../../plet_rusle/reference/EastFork_plet_inputs.xlsx)
with model ID 61063 and SHA-256
`8ae5ebb0069f3eff95f332215f96c51eb5d4b7149a162b3674ba888097b69fba`.
This is a 25-sheet input export with no formulas or simulated results.
The checks below use the [EPA PLET guide, Appendix C](https://www.epa.gov/system/files/documents/2024-10/user-guide-oct-24-update_final_508-full.pdf#page=49)
and EF-4 conventions. They establish consistency between the exported
inputs and the example. An independent PLET output file and the rainfall
record period would be needed to establish agreement with the original run.

1. Join sheets 1, 2, 4, 5, 8 and 9 on the first 12 digits of
   `WATERSHED`. Join `parcel_huc` to `input_land_cover` by parcel in the
   [deterministic package](../../../plet_rusle/deterministic/). Use the
   framework's clipped parcel areas. Deduct 0.05 ha at each of the two
   lot hosts, leaving 49,230.25933 ha of background. The repeated HUC
   acreage sets the scale for sediment delivery only. Avoid summing it
   over covers. The dominant HUC covers less than 75% of 143 parcels.
2. Convert sheet 1 event inches to mm, giving depth `D`. The selected
   correction factors in the HUC package reproduce the event depth as
   `25.4 × annual_rain_in × rain_adjustment / (rain_days × day_fraction)`.
   On the [reconstruction grid](../../../plet_rusle/rebuild.md#rainfall-review)
   test rain adjustments of 0.840–0.900 and day fractions of 0.350–0.500
   in 0.001 increments. Retain pairs within relative error 1e-7. Sixteen
   HUCs have one compatible pair. HUCs 050902021005 and 050902021101
   each have 31. The factors cannot be identified from event depth alone.
   Sheet 9 reports zero irrigated acres throughout.
3. With zero initial abstraction, annual runoff in mm is
   `rain_days × day_fraction × D² / (D + 25400/CN − 254)`. Use sheet 6
   and the sheet 1 soil group. In EF-4, the infiltration proxy equals
   adjusted annual rain times the Soil Infiltration fraction. The
   area-weighted results are 181.76 mm/yr of runoff and 295.45 mm/yr of
   infiltration. Neither measures tile flow.
4. Use sheet 7 for runoff and 7a for groundwater. The sheet 2 counts
   times Animal Weight, using HOG for SWINE, give at most 108.91 lb per
   crop-plus-pasture acre. All 18 HUCs fall in the low class under either
   agricultural or total acreage. Both manure-month columns are zero.
   These defaults select the concentration row. EF-4 accounts separately
   for its two illustrative operations. Multiply mm by mg/L and 0.01 to
   get kg/ha/yr. For urban land, calculate each of nine sheet 6a runoff
   depths first. Weight its product with Urban pollutant concentration
   by the sheet 8 share. Multiply the urban infiltration fraction by
   0.4565 for pervious area. Urban rows have no single curve number or
   modeled sheet and rill component.
5. For nonurban land, multiply sheet 5 factors R, K, LS, C and P by
   `907.18474 / 0.40468564224` for gross kg/ha/yr. Apply either one or
   [the drainage-area factor](../../../delivery.md#transport-boundary)
   `0.417662 × (huc_acres / 640)^(-0.134958) − 0.127097` once. Multiply
   sediment by the sheet 4 soil fractions and enrichment of two, yielding
   0.0016 kg TN and 0.000616 kg TP per kg. Add these terms to runoff
   chemistry. Weight by `net_background_ha` for baseline loads and
   `cover_ha` for the enrolled loads. Include the animal terms once
   in the baseline. They remain unchanged after treatment. Other delivery factors are one.

For example, the Fivemile cropland row (050902021102) uses soil group B
and CN 78. Its 184.34 mm/yr runoff carries 0.553 kg TP/ha/yr before
sediment. Gross erosion is 7,331.20 kg/ha/yr and the area relation passes
913.13 kg/ha/yr. Adding sediment-bound P gives surface TP of 5.069 and
1.116 kg/ha/yr respectively. Groundwater adds 0.197 in either case.
These 280 whole host parcels differ from the 309 crop intersections in
the Fivemile study.

## Verification and limits

Use the linked EF-4 commands with diagnostics. The table index is
`report/diagnostics/index.json`. Match the initial
`load_parameters` rows by parcel. Where a manure receiver has a
`sampled_concentration` field, use that background value before manure.
For pathway mass checks multiply reported parcel rates by the full parcel
area. On the workbook side use net background area and add the two
surface contributions in `afo_load_components`. Compare the enrolled
sums with `bmps` and the baseline, scenario and negative change with the
outlet records. Full-precision calculations used absolute tolerance
1e-8 or relative tolerance 1e-10. The CSVs retain 12 significant digits.

Across represented land, gross sheet and rill erosion is 362.23 million
kg/yr. The HUC-area calculation passes 50.65 million kg/yr. Urban runoff
adds 86,127 kg TSS/yr in either case. The lumped delivery relation cannot
resolve retention at the field edge separately from channel deposition.
Independent sediment observations and matched field management are needed
to choose between these assumptions. Keep both as sensitivity cases.
