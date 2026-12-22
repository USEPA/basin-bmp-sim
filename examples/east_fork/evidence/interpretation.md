# What can the East Fork results support?

**Use the Fivemile pilot to ask what would change a BMP ranking.** It
estimates the difference in long-term annual mass leaving the selected
crop area under specified assumptions. Reproducing the calculation can
explain a ranking. Recommending a practice for a particular farm or
predicting a change at a monitoring station requires further evidence.

The [decision register](decision_register.csv) records each
decision, its alternatives and a review test. The [source guide](source_guide.csv)
gives editions, page numbers and limits of transfer. D29, D30 and D31
are study design choices. D01 through D28 remain under review.
No independent review is recorded for any of the 31 entries.
The checks below include supporting experiments from the linked guides.
Some cover the full East Fork controls or a smaller selection of hosts.
Keep their areas and results separate from the 309 Fivemile units.

The [Fivemile pilot](../fivemile/pilot/readme.md) uses the packaged
statistical annual model with unit delivery. Three reference studies
compare the same plans under uniform rates, persistent field rates and
those same field rates with uncertain practice effects and failures.
Five additional studies isolate pathway and spatial uncertainty.
The [susceptibility study](../fivemile/pilot/readme.md#nutrient-management-and-shallow-phosphorus)
and [waterway studies](../science/waterway/readme.md) distinguish the mass
that can respond to a practice from the mass that reaches it.
The [whole-host comparison](../science/transport/readme.md) uses separate
land and inputs to compare the statistical and PLET/RUSLE models.

## What is being compared?

| Decision | Study assumptions | What still needs evidence |
|---|---|---|
| D01 · Benefit | Subtract treated from baseline mass in kg/yr. A positive difference means a reduction. | Confirm which additional changes are feasible under current management. |
| D02 · Dates | The 2017 drainage map, 2022–2024 crop screen and FY 2025 prices serve different purposes. | Align weather, land use, management and observations for a historical reconstruction. |
| D03 · Place | [Fivemile Project 1a](https://dam.assets.ohio.gov/image/upload/epa.ohio.gov/Portals/35/nps/Approved%209-Element%20Plans/FivemileCreek-EastForkLittleMiami.pdf#page=56) (S01) describes about 1,363 priority acres. Its modeled 1,400 acres set the pilot scale. | Recover project boundaries, SWAT assumptions and unique enrolled acreage before evaluating the project. |
| D04 · Targets | Compare continuous reductions. Thresholds count evaluations that meet or exceed a chosen level. | Match the pollutant, allocation, endpoint and time basis before any compliance comparison. |
| D05 · Endpoint | Unit delivery preserves the crop-source change. The [control outlet](../landscape/readme.md) lies in Salt Run. | Verify the intended station, contributing area and routing. |
| D06 · Coverage | The original parcels cover 38.03% of the mapped domain. The pilot uses a smaller crop subset. | A whole-watershed percentage needs the full baseline at that endpoint. |
| D07 · Boundaries | Clip parcels to the subwatershed and check that areas reconcile. | Check actual field edges and cross-boundary drainage. |
| D08 · Eligibility | The [crop screen](../fivemile/pilot/land.md) retains 3,635.75 ha with mapped corn or soybean in all three years. | Verify rotations, operable units and suitability for each practice. |
| D09 · Prior use | [County ratios](../landscape/county_practices.csv) (S15) test sensitivity to excluding existing practices. | Verify field histories and distinguish renewals from new treatment. |

## What determines the mass that can change?

An outside contribution cancels in a paired difference if its **delivered**
mass is unchanged and the contributions add. If a wetland intercepts that
load or altered flow changes retention, recalculate both sides. Within a
treated field, the starting load sets the mass available for removal.

The [connected wetland example](../science/wetland/readme.md) checks D11, D15 and D16
together. It holds one design and six modeled links fixed while
changing contact. The wetland's effect is zero above the host. Only
the assumed delivered portion of removal reaches the lower point.
The example separates the general evidence for bypass and nested
measurements from the illustrative coefficients used for testing.

| Decision | Study assumptions | What still needs evidence |
|---|---|---|
| D10 · Starting loads | The Fivemile and cultivated watershed curves preserve expected rates of 25 kg TN, 1.3 kg TP and 250 kg TSS per hectare per year. The [source comparison](../sources/readme.md) reviews regional data. The original variable watershed inputs use those numbers as medians. | Estimate local rates by management and site. Reserve independent observations. |
| D11 · Pathways | The reference studies allocate 30%, 40% and 30% of TN and TP to surface, shallow and deep flow. The [sensitivity studies](../fivemile/pilot/readme.md#can-pathway-shares-reverse-a-ranking) retain those means at concentrations 80 and 8. All TSS uses surface flow. A [waterway test](../fivemile/pilot/readme.md#how-much-mass-can-a-practice-affect) varies contact separately. | In the reference, mapped drainage affects offer weights only. Verify contributing area, pollutant mass reaching treatment and removal conditional on contact. |
| D12 · Runoff | Reconstruct rainfall and runoff from workbook inputs. Multiple input pairs can fit a reported total. | Identify the station, records and weather window. |
| D13 · Erosion and chemistry | Trace sediment, attached nutrients and dissolved loads separately using [PLET Appendix C](https://www.epa.gov/system/files/documents/2024-10/user-guide-oct-24-update_final_508-full.pdf) (S17). | Check local soil, slope, management and chemistry against independent data. |
| D14 · Livestock | The four controls and crop pilot exclude explicit animal sources. The [livestock studies](../livestock/readme.md) compare local scenarios separately. | Verify stocking, receiving land and overlap with background loads. |
| D15 · Other sources | The [source inventory](../sources/source_scope.csv) preserves unknown terms. | Quantify untreated land, facilities, septic systems and channels for a complete budget. |
| D16 · Delivery | Test field, reach and lake losses separately. Apply each loss once. | Check connectivity, travel times and Harsha Lake retention. |
| D17 · Monitoring | The [station screen](../transport/monitoring.csv) flags the EFI and ELI discrepancy in S02. | Resolve station identity, sample methods and high-flow coverage. Hold out sites or years before fitting. |

## Which practices and uncertainties matter?

| Decision | Study assumptions | What still needs evidence |
|---|---|---|
| D18 · Cover crops | [Field comparisons](../practices/field_evidence.md) distinguish tile nitrate from total nitrogen. The stochastic shallow TP effect spans both increases and reductions. | Check species, establishment and the high-tillage condition for PLET phosphorus and sediment credit. |
| D19 · No-till | Dissolved and total phosphorus can change in opposite directions (S34). | Match previous tillage, residue and phosphorus forms to the field. |
| D20 · Nutrient management | A timing sensitivity limits shallow TP credit to susceptible mass. [S21](../practices/readme.md) distinguishes recent application losses from legacy phosphorus. | Determine the local share attributable to the affected applications and the effect on that share. |
| D21 · Combinations | Compare single practices separately. The [stacking example](../practices/stacks.md) applies later effects to remaining loads. | Verify compatible operations and their joint response. |
| D22 · Failure | The Fivemile decision studies share a failure probability by response profile drawn uniformly from 0.05 to 0.25. The annual model samples each placement's outcome. Failure retains 25% of its signed effect. | Determine whether observed effectiveness already includes failed installations and how long failures persist. |
| D23 · Costs | [Ohio schedules](../practices/costs.md) (S45 and S46) separate resource cost from public payment for one implementation. | Verify contract terms, renewal, savings and producer costs over time. |
| D24 · Enrollment | Compare uniform, area-weighted and drainage-weighted offers. Track inclusion under each cap. | Independently test participation and whether the targeted fields export more nutrients. |
| D25 · Dependence | Field rates persist across plans. Compare [independent, clustered and regional draws](../fivemile/pilot/land.md#spatial-sharing-among-crop-units). Separately [vary contact by sediment load](../fivemile/pilot/load_contact.md). | Test local clustering, load–response dependence and correlations across practices. |
| D26 · Constraints | [Matched land and equal spending limits](../fivemile/pilot/readme.md) separate practice performance from affordable area. | Choose the relevant constraint and a meaningful difference for a particular program. |
| D27 · Precision | The [paired decision studies](../science/decision_metrics.md) use two independent blocks. Their standard errors have one degree of freedom. [Precision notes](../fivemile/pilot/precision.md) describe the limits. | Repeat the full experiment with independent seeds and more draws before interpreting small differences. |
| D29 · Time | Compare average annual reductions. The reported threshold fractions describe individual evaluations. | Evaluate long-term targets after averaging transient performance. Annual reliability needs explicit weather years. |
| D30 · Separation | Compare fixed effects on uniform and variable field loads. The stochastic study repeats placement events while holding the map and response setting fixed within a cell. | Separate persistent site variation from observation error and common shocks. |
| D31 · Contributions | Check how much placement matters within a map. Use the [paired decision studies](../fivemile/costs/decisions.md) to compare rankings and the cost of keeping a fixed choice. Review the [crossed variance components](../../../docs/crossed_factor_analysis.md) and paired differences. | Shares depend on the chosen ranges, design and number of replicates. They cannot identify real-world causes alone. |

## D28 · Reproducibility and release review

1. **Check the calculation.** Preserve the [control file hashes](baseline_files.csv),
   [supplementary input hashes](supplementary_inputs.csv), seeds and run
   settings. Rebuild offline and compare inventories, prices, baseline and
   treated masses, and paired results. Use the
   [revision checks](../research/verification.md) when a control changes.
2. **Check the evidence.** Reconcile the exported results with the saved
   framework evaluations. An independent PLET run with matching inputs and
   a separate comparison against observations remain open. Keep the
   distinction between these two checks in any summary.
3. **Check attribution and permissions.** The [land metadata](../landscape/source.json)
   identifies the USGS Annual NLCD service and the USDA NASS Cropland Data
   Layer extracts from [Colin Hill's mirror](https://source.coop/chill/usda-cropland-data-layer/README.md)
   (S31). Retain the [drainage metadata](../transport/source.json)
   and credit Valayamkunnath et al. (2020), [AgTile-US v1](https://doi.org/10.6084/m9.figshare.11825742.v1),
   [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The study
   clipped and re-encoded the raster, then intersected it with crop polygons
   and summarized the overlap. Check redistribution terms for each extract,
   workbook, reference document and field record included in a release.
   Keep confidential management histories outside public outputs.
4. **Record the review.** Document the reviewer, date, evidence, exceptions
   and scope of any authorized use in the register. The study
   carries no agency approval or site-specific recommendation.
