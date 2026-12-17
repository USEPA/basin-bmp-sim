# What reaches the edge of the modeled land?

The two deterministic formulations disagree substantially about the amount
and form of phosphorus. With every delivery factor set to one, sediment
carries **86.1% of the PLET/RUSLE background TP**. The statistical formulation
assigns **70% of background TP to subsurface pathways**. This difference
affects which treatment mechanisms can reach the modeled load. It merits
investigation before comparing practice performance.

The accounting covers **49,230.36 ha, or 38.03% of the mapped domain**.
The reported boundary is the sum of these parcel sources under unit delivery.
An outlet ID provides an accounting location. Inferring river loads requires
additional evidence on contributing sources and transport.

## Run the comparison

After [installation](../../../readme.md#install), run any of the
[five source studies](../science/sources/readme.md) directly from the repository
root. This example evaluates the statistical background without operations.

```bash
basin-bmp-run examples/east_fork/science/sources/study_stat.yaml outputs/source_stat
basin-bmp-report --diagnostics outputs/source_stat
```

For all five studies and the independent accounting checks, choose a fresh
output directory and allow several minutes. Everything runs offline.

```bash
python -m scripts.east_fork_sources outputs/east_fork_sources
python -m pytest scripts/test_east_fork_source*.py
```

On shells that do not expand wildcards, use
`python -m pytest scripts -k east_fork_source`. The test suite includes a
full rebuild. The [comparison](../../../scripts/east_fork_sources.py) invokes
the standard study runner for each case. It reads verified annual records and
diagnostics from `studies/<case>/runs/untreated`. The study manifests and
databases remain in the output directory. For example, run
`basin-bmp-report --diagnostics outputs/east_fork_sources/studies/plet_animals`
to export the animal and load parameter tables. The four distributed studies
retain their [original inputs](../evidence/baseline_files.csv). The warning
about assignments below 75% flags parcels crossing divides. Review them with the [landscape check](../landscape/readme.md).

Open `source_comparison.svg` first. The upper bars show components within
PLET/RUSLE. The lower plot shows how transferring different managed surface
rates changes the statistical background. Each run uses an empty intervention
inventory, evaluation base seed 1234 and fixed deterministic inputs.
The framework assigns the evaluation seed for each retained record. The two
animal-free backgrounds retain the original land under the teaching lots.
The other three cases change one assumption at a time.

| Formulation and case | TN, kg/yr | TP, kg/yr | TSS, kg/yr |
|---|---:|---:|---:|
| Statistical background | 1,230,759 | 63,999 | 12,307,590 |
| Statistical with managed surface transfer | 1,244,757 | 65,581 | 12,307,590 |
| Statistical with illustrative animals | 1,231,040 | 64,072 | 12,307,565 |
| PLET/RUSLE background | 960,372 | 259,125 | 362,312,313 |
| PLET/RUSLE with illustrative animals | 960,654 | 259,197 | 362,311,580 |

Use these rounded values for reproducibility checks. The full
`source_balance.csv` compares the reconstructed and evaluated masses.
For each pollutant, start with background, subtract the background displaced
by feedlots, add direct runoff and manure-field release, and include the
signed management difference only for the transfer case. New treatment,
new releases from treatment and downstream losses are all zero by design.
Each initial and final parcel mass and the endpoint must agree within
`1e-7 + 1e-10 × |expected|` in the recorded units. This tolerance concerns
floating-point arithmetic. It says nothing about prediction error.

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
the 16-year experiment. Each watershed grew corn and soybeans in rotation.
All used contour farming and cereal rye after soybeans. Two used chisel
tillage and two used no-till. These measurements already include management.
Adding a full cover crop or no-till credit to them could count a practice
twice. This run awards **no new practice credit**.

Use [the eight crop-phase records](coshocton_surface.csv) for surface
**total** N and P. The nitrate concentration or loss alone would miss
other forms of nitrogen. Each crop phase represents eight years. Average
the two phases per watershed and then average the four watershed means.
This gives each site equal influence and keeps paired crops together.

| Watershed | Hydrologic soil group | Annual surface runoff, mm | TN, kg/ha/yr | TP, kg/ha/yr |
|---|---|---:|---:|---:|
| 109 | B | 21.5 | 3.20 | 0.850 |
| 113 | C | 81.0 | 12.60 | 0.600 |
| 118 | C | 133.5 | 10.70 | 1.000 |
| 123 | C | 166.5 | 18.90 | 0.850 |
| Equal-weight sensitivity | Mixed | 100.625 | 11.35 | 0.825 |

The [crop intersection](../landscape/readme.md) restricts the transfer to
3,635.75 ha on 309 hosts inside Fivemile Creek. The area is cultivated
in Annual NLCD 2024 and mapped as corn or soybeans in each of 2022–2024.
This screen allows repeated crops. It cannot verify rotation, site slope,
drainage, tillage or prior rye use. The Fivemile hosts in this screen
all inherit soil group B. Only one reference watershed is in group B.
The reference sites cover 0.55–0.79 ha each with slopes of 7–13%.
The equal-weight case tests transfer across this small set. The individual
cases show how fragile that transfer can be.

For each intersected parcel, multiply the change in surface rate by only
the intersected hectares. Divide that mass change by the whole parcel area
to adjust the model's parcel-average surface rate. For example, 2 ha of
managed land in a 10 ha host changes its TN surface rate to
`0.8 × 7.50 + 0.2 × 11.35 = 8.27 kg/ha/yr`. Keep both subsurface masses
fixed. The reported soil loss provides context for erosion and cannot
establish measured TSS at the modeled endpoint.

The pooled case increases modeled annual TN by 13,997.64 kg and TP by
1,581.55 kg. Even the **sign** of the TN difference depends on the reference
watershed. `managed_comparison.csv` shows the four independent substitutions
by arithmetic. The [managed study](../science/sources/study_managed.yaml)
runs the pooled substitution using the [prepared statistical
formulation](../science/sources/formulation_managed.yaml). The package uses
explicit pathways and excludes illustrative animal operations. Treat this
as a baseline sensitivity only. Existing management would need to be
reconciled with eligibility before using the package for new placements.

The uniform rates still apply outside this narrow transfer. No field-level
tile inventory supports a subdivision of the two subsurface pathways.
[Pease et al. (2018)](https://www.sciencedirect.com/science/article/pii/S0380133017301934)
(S37) found an average subsurface TP share of 69% across 38 artificially
drained Ohio fields. Its proximity to the control's 70% cannot establish
a 40/30 split or validate the assumption on other land classes.

## D12 · Water and weather checks

The [water reconstruction](../../../scripts/east_fork_source_water.py)
uses the realized deterministic inputs and calculates each parcel's fluxes
independently of the production kernels. The [EPA PLET guide](https://www.epa.gov/system/files/documents/2024-10/user-guide-oct-24-update_final_508-full.pdf#page=49)
(S17, Appendix C, equations 1–3) documents the event method. For the
distributed inputs, effective days equal rainy days times the runoff-day
fraction. Event depth times effective days must equal annual precipitation
times the rain correction. With storage S in millimetres given by
`25400 / CN − 254`, subtract initial abstraction from event depth, flooring
the excess at zero. Event runoff is the squared excess divided by excess
plus S. Multiply by effective days for the annual estimate. Urban categories
use their own curve numbers before the area-weighted sum.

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

The [paired reconstruction](../../../scripts/east_fork_source_climate.py)
holds workbook event depth, annual rainfall and rainy days fixed. It
uses the [existing search grid](../plet_rusle/rebuild.md#rainfall-review).
Sixteen HUCs have one compatible pair. West Fork (050902021005) and Indian
Creek (050902021101) each have 31. The respective runoff ranges are
167.33–179.28 and 174.10–186.54 mm/yr. The selected pairs reproduce annual
runoff of 89.48 million m³ and modeled infiltration of 145.45 million m³.
Read `rainfall_pairs.csv` one candidate at a time. No probabilities are
assigned, and these checks do not constrain the existing stochastic controls.

### Independent regional comparison

[USDA ECB-WQ](https://doi.org/10.15482/USDA.ADC/27153825.v1) (S35) supplies
daily measurements for Ohio sites B (Wood County) and C (Seneca County).
[King et al. (2025), Table 1 and sections 3–4](https://doi.org/10.1002/jeq2.20675)
(S36) describe monitoring and management. Sum complete calendar years at
each outlet, including leap days. B contributes 2015–2022 and C contributes
2021–2022. Exclude partial 2020 for C. The [daily subset](ecb_wq_daily.csv)
preserves missing values. The calculation rejects missing days or invalid
depths within those windows.

Over 20 surface outlet-years the mean is **40.21 mm/yr**. The corresponding
20 tile outlet-years average **177.95 mm/yr**. Sites B and C have different
record lengths, so B contributes more outlet-years. Surface and tile
drainage areas can differ even at the same field. Keep them separate.
Modeled East Fork cropland averages **182.32 mm/yr of surface runoff**
under different precipitation, soil assignments, drainage and management.
This difference calls for a local runoff check. It supplies no calibration
factor. The tile observations cannot stand in for modeled infiltration.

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

The [operation check](../../../scripts/east_fork_source_animals.py)
reconstructs the [mass-based method](../../../docs/bundled_models/animal_feeding_operations.md)
with 365 days in the two fixed teaching cohorts. Both operations reach
the uncollected nutrient supply limit. Production equals offsite export,
handling loss, application, direct release and uncollected residual.
Field export is a subset of application. Only direct release and the
exported portion of land application enter the water-quality budget.
The two 0.05 ha lots displace their host background. This explains the
25 kg/yr decline in statistical TSS when the teaching operations are added.

In `animal_balance.csv`, receiving parcel 3 serves both operations.
The second operation also uses parcel 4 in the statistical control and
parcel 14 in PLET/RUSLE at the chosen seed. Aggregate nutrient release
before displacement agrees, but a particular parcel's exposure can differ.
The operations illustrate the accounting. Animal numbers and manure
destinations still require local evidence.

The [source inventory](source_scope.csv) distinguishes modeled sources,
teaching assumptions and unmeasured terms. The 80,226.89 ha beyond the
modeled parcels, real livestock, wastewater discharges, failing septic
systems, channel erosion and reservoir processes remain unresolved. Missing
terms have no assigned zero load. See [Ohio EPA's preliminary modeling
report](https://dam.assets.ohio.gov/image/upload/epa.ohio.gov/Portals/35/tmdl/EastForkLMR_PMR_Final.pdf)
(S02) and [source leads](../evidence/source_guide.csv) S07 and S12.
A closed arithmetic balance on represented land cannot support whole-river
validation or compliance claims.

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
  Preserve the source precision. The script uses these data for comparison
  only. No concentration averages are multiplied by annual discharge.
