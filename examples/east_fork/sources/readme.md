# What reaches the edge of the modeled land?

At full delivery, sediment carries **86.1% of PLET/RUSLE total
phosphorus (TP)**. The statistical control assigns **70% of TP to
subsurface flow**. This changes how much mass a surface practice can
reach before its efficiency even enters the calculation.

Outlet 1 sums the represented parcel loads (49,230.36 ha, 38.03% of
the domain). Estimating river loads also requires missing sources and
downstream transport.

## Run the comparison

After [installation](../../../readme.md#install), run any of the
[three source studies](../science/sources/readme.md) directly from the repository
root. This example evaluates the statistical background.

```bash
basin-bmp-run examples/east_fork/science/sources/study_stat.yaml outputs/east_fork/science_sources_study_stat
basin-bmp-report --diagnostics outputs/east_fork/science_sources_study_stat
```

For an independent reconstruction of all three source budgets, run the
[offline source checks](../tests/test_sources.py). Allow several minutes.

```bash
python -m pytest examples/east_fork/tests/test_sources.py
```

Tests reconstruct water, rainfall, sediment and nutrients from retained
records. Use the [workflow guide](../research/workflows.md#sources-matched-inventories-and-delivery)
to save `source_balance.csv` (all cases), `land_classes.csv` (class
totals) and `managed_comparison.csv` (alternative managed rates).
The [manifest](../evidence/baseline_files.csv) identifies control inputs.
Review subwatershed assignments below 75% in the [landscape check](../landscape/readme.md).

All three studies use empty inventories, fixed inputs and evaluation
base seed 1234. Only the managed case changes statistical surface
nutrient rates within mapped Fivemile crops.

| Formulation and case | TN, kg/yr | TP, kg/yr | TSS, kg/yr |
|---|---:|---:|---:|
| Statistical background | 1,230,759 | 63,999 | 12,307,590 |
| Statistical with managed surface transfer | 1,244,757 | 65,581 | 12,307,590 |
| PLET/RUSLE background | 960,372 | 259,125 | 362,312,313 |

Reconcile unrounded masses in `source_balance.csv`. Add the signed
management difference only for the transfer case. New treatment,
releases and downstream losses are zero. For each parcel and endpoint
the tolerance `1e-7 + 1e-10 × |expected|` checks arithmetic only.

## D10 and D11 · What if existing management changes the baseline?

The statistical controls assign each hectare the same annual TN, TP and
TSS rates of 25, 1.3 and 250 kg. The [pathway fractions](../statistical/pathways.md)
place 30% of each nutrient in surface runoff, 40% in shallow flow and 30%
in deep flow. TSS stays on the surface. A surface-only comparison therefore
starts from **7.50 kg TN and 0.39 kg TP per hectare per year**.

### Evidence for one managed rotation

[USDA MANAGE v6](https://doi.org/10.15482/USDA.ADC/1372907) (S33) contains
records from four small watersheds near Coshocton, Ohio. [Shipitalo et al.
(2013), Table 3](https://doi.org/10.2136/sssaj2013.01.0045) (S34) describes
the 16-year corn–soybean rotation. All sites used contour farming and
cereal rye after soybeans, two with chisel tillage and two with no-till.
These measurements already include management. The transfer awards **no
new practice credit** to avoid double counting.

Use [eight crop-phase records](coshocton_surface.csv) for surface total
N and P. Nitrate alone omits other forms. Average the two eight-year
phases per watershed, then weight all four watershed means equally.

| Watershed | Hydrologic soil group | Annual surface runoff, mm | TN, kg/ha/yr | TP, kg/ha/yr |
|---|---|---:|---:|---:|
| 109 | B | 21.5 | 3.20 | 0.850 |
| 113 | C | 81.0 | 12.60 | 0.600 |
| 118 | C | 133.5 | 10.70 | 1.000 |
| 123 | C | 166.5 | 18.90 | 0.850 |
| Equal-weight sensitivity | Mixed | 100.625 | 11.35 | 0.825 |

The [crop intersection](../landscape/readme.md) covers 3,635.75 ha on
309 hosts classified as cultivated in Annual NLCD 2024 and as corn or
soybeans in each of 2022–2024. It allows repeated crops and cannot
verify rotation, slope, drainage, tillage or prior rye. All selected
hosts inherit soil group B. Only one reference watershed shares that
group. Reference sites span 0.55–0.79 ha and 7–13% slopes.

Weight the surface rate by intersected area, leaving subsurface mass
fixed. For 2 managed ha on a 10 ha host, TN becomes
`0.8 × 7.50 + 0.2 × 11.35 = 8.27 kg/ha/yr`. Soil loss alone cannot
establish measured TSS at the endpoint.

The [managed study](../science/sources/study_managed.yaml) with [explicit
pathways](../data/sources/formulation_managed.yaml) increases TN by
13,997.64 kg/yr and TP by 1,581.55 kg/yr. Substituting each reference
watershed separately in `managed_comparison.csv` can even reverse the
TN result. Verify local management before assigning new practices.

The uniform rates still apply outside this narrow transfer. No field-level
tile inventory supports a subdivision of the two subsurface pathways.
[Pease et al. (2018)](https://www.sciencedirect.com/science/article/pii/S0380133017301934)
(S37) found an average subsurface TP share of 69% across 38 artificially
drained Ohio fields. Its proximity to the control's 70% cannot establish
a 40/30 split or validate the assumption on other land classes.

## D12 · Water and weather checks

The [independent reconstruction](../tests/test_sources.py) checks each
parcel against the [EPA PLET guide](https://www.epa.gov/system/files/documents/2024-10/user-guide-oct-24-update_final_508-full.pdf#page=49)
(S17, Appendix C, equations 1–3).

1. Effective days = rainy days × runoff-day fraction. Event depth ×
   effective days must equal annual precipitation × rain correction.
2. Compute storage in mm as `S = 25400 / CN − 254` from curve number CN.
   Excess = max(0, event depth − initial abstraction).
3. Annual runoff = effective days × excess² / (excess + S). For urban
   land, compute each category separately before weighting by area.

| Area-weighted PLET depth across represented land | mm/yr |
|---|---:|
| Annual precipitation | 1,163.90 |
| Corrected precipitation used for event accounting | 1,014.42 |
| Modeled runoff | 181.76 |
| Infiltration used for groundwater chemistry | 295.45 |
| Raw precipitation less runoff and infiltration | 686.69 |

Corrected precipitation is an intermediate quantity. The residual includes
water outside the model's effective rainfall and other unallocated water.
It cannot identify evapotranspiration, storage changes or measured recharge.
The `recharge_mm` field denotes the infiltration proxy used by the model.

The [paired check](../tests/test_sources.py) fixes event depth, rainfall
and rainy days on the [reconstruction grid](../plet_rusle/rebuild.md#rainfall-review).
Sixteen HUCs have one compatible pair. West Fork (050902021005) and Indian
Creek (050902021101) each have 31, giving runoff ranges of 167.33–179.28
and 174.10–186.54 mm/yr respectively. The selected pairs yield 89.48
million m³/yr runoff and 145.45 million m³/yr infiltration. Candidates
in `rainfall_pairs.csv` carry no probabilities or stochastic constraints.

### Independent regional comparison

[USDA ECB-WQ](https://doi.org/10.15482/USDA.ADC/27153825.v1) (S35) supplies
daily measurements for Ohio sites B (Wood County) and C (Seneca County).
[King et al. (2025), Table 1 and sections 3–4](https://doi.org/10.1002/jeq2.20675)
(S36) describe monitoring and management. Sum complete calendar years at
each outlet, including leap days. B contributes 2015–2022 and C contributes
2021–2022. Exclude partial 2020 for C. The [daily subset](ecb_wq_daily.csv)
preserves missing values. The calculation rejects missing days or invalid
depths within those windows.

Across 20 outlet-years each, surface runoff averages **40.21 mm/yr**
and tile flow **177.95 mm/yr**. B contributes more years. Drainage
areas can differ even within a field, so keep outlets separate.

East Fork modeled cropland averages **182.32 mm/yr surface runoff**.
The difference warrants local checks. Rainfall, soils, drainage and
management differ, precluding direct calibration. Tile discharge cannot
substitute for modeled infiltration.

## D13 · Where the sediment and chemical loads come from

The [workbook rebuild](../plet_rusle/rebuild.md) identifies the distinct
runoff and groundwater tables. Multiply depth in mm, concentration in mg/L,
hectares and 0.01 to obtain kilograms. Urban surface chemistry combines
nine category fluxes per HUC. The nonurban calculation multiplies the five
RUSLE factors and converts short tons/acre to kg/ha using
`907.18474 / 0.40468564224`. Internal sediment delivery is one here.
Multiply sediment mass by soil nutrient percent divided by 100 and by
enrichment to reconstruct attached nutrients.

| PLET/RUSLE background, kg/yr | Runoff chemistry | Sediment component | Groundwater proxy |
|---|---:|---:|---:|
| TN | 172,299.69 | 579,561.90 | 208,510.56 |
| TP | 26,869.17 | 223,131.33 | 9,124.55 |
| TSS | 86,126.73 | 362,226,186.43 | 0 |

Nonurban TSS here is modeled sheet and rill sediment under unit delivery.
Urban TSS comes from runoff chemistry. Treating all eroded material as
delivered is a strong assumption. Use the [delivery comparison](../delivery.md)
to explore sensitivity. Check concentration definitions, local cover and
conservation factors before deriving intervention effects.

Inspect `parcel_water_and_mass.csv` for reconstructed values. In
`land_classes.csv`, each of seven land cover and hydrologic soil groups
reports summed source mass and mass divided by summed area. These groups
describe the original dominant labels, including the documented barren
and wetland reclassifications. `huc_sources.csv` applies each host's rate
to its actual intersections while retaining its original dominant HUC
forcing. Only the Fivemile intersection receives the management adjustment.
The geographic split preserves total mass and cannot establish routing.
Area columns repeat by pollutant. Sum them for one pollutant at a time.

## D14 and D15 · Animal operations and missing sources

These studies omit explicit animal sources. Background rates may already
include manure losses. Before adding [livestock](../livestock/readme.md),
verify lot areas, current management and receiving fields. Count only
manure losses reaching water, once.

The [source inventory](source_scope.csv) leaves 80,226.89 ha outside
the modeled parcels, local livestock, wastewater, failing septic systems,
channel erosion and reservoir processes unquantified. Missing mass
cannot be assumed zero. See [Ohio EPA's preliminary modeling report](https://dam.assets.ohio.gov/image/upload/epa.ohio.gov/Portals/35/tmdl/EastForkLMR_PMR_Final.pdf)
(S02) and [source leads](../evidence/source_guide.csv) S07 and S12.
An arithmetic match cannot verify whole-river predictions or compliance.

## Source file provenance

Both extracts were prepared on December 14, 2026. The source IDs refer
to the [guide](../evidence/source_guide.csv) and [decision register](../evidence/decision_register.csv).

- S33, [MANAGE v6 archive](https://ndownloader.figshare.com/files/44335955),
  SHA-256 `6fc1a76169fd57652ba51c258a4a95d69109ed3906baf7538da0acf3ecce1063`.
  From the Access table `ag runoff load Oct 2021` take record IDs 391–398.
  Use the crop phase and rye history in Land Use, watershed number, years,
  tillage, contouring, soil, slope, hectares and the average annual runoff,
  soil loss, Total N and Total P columns. Retain the database rounding.
  Exclude the disked extended rotations with different crop and manure inputs.
- S35, [ECB precipitation and discharge](https://ndownloader.figshare.com/files/49569036),
  SHA-256 `bc087998efb13a1578b37c7668a778564a6e734712929f88c3145f1fa1ee6cf2`.
  Skip the second header row. Keep the date and B through C4 columns.
  Convert dates to ISO calendar dates. B and C give precipitation in mm,
  outlets 1 and 3 surface discharge in mm, and 2 and 4 tile discharge in mm.
  Preserve the source precision. The independent check uses these data for comparison
  only. No concentration averages are multiplied by annual discharge.
