# What can the East Fork results support?

**Use the Fivemile pilot to ask what would change a BMP ranking.** It
estimates the difference in long-term annual mass leaving the selected
crop area under specified assumptions. Reproducing the calculation can
explain a ranking. Recommending a practice for a particular farm or
predicting a change at a monitoring station requires further evidence.

The [decision register](../evidence/decision_register.csv) records each
decision, its alternatives and a review test. The [source guide](../evidence/source_guide.csv)
gives editions, page numbers and limits of transfer. D29, D30 and D31
are confirmed study choices. D01 through D28 remain under review.
The checks below include supporting experiments from the linked guides.
Some cover the full East Fork controls or a smaller selection of hosts.
Keep their areas and results separate from the 309 Fivemile units.

## What is being compared?

| Decision | Basis for the demonstration | What still needs evidence |
|---|---|---|
| D01 · Benefit | Subtract treated from baseline mass in kg/yr. A positive difference means a reduction. | Confirm which additional changes are feasible under current management. |
| D02 · Dates | The 2017 drainage map, 2022–2024 crop screen and FY 2025 prices serve different purposes. | Align weather, land use, management and observations for a historical reconstruction. |
| D03 · Place | [Fivemile Project 1a](https://dam.assets.ohio.gov/image/upload/epa.ohio.gov/Portals/35/nps/Approved%209-Element%20Plans/FivemileCreek-EastForkLittleMiami.pdf#page=56) (S01) describes about 1,363 priority acres. Its modeled 1,400 acres set the pilot scale. | Recover project boundaries, SWAT assumptions and unique enrolled acreage before evaluating the project. |
| D04 · Targets | Compare continuous reductions. Thresholds illustrate how often a modeled plan clears a chosen level. | Match the pollutant, allocation, endpoint and time basis before any compliance comparison. |
| D05 · Endpoint | Unit delivery preserves the crop-source change. The [control outlet](../landscape/readme.md) lies in Salt Run. | Verify the intended station, contributing area and routing. |
| D06 · Coverage | The original parcels cover 38.03% of the mapped domain. The pilot uses a smaller crop subset. | A whole-watershed percentage needs the full baseline at that endpoint. |
| D07 · Boundaries | Clip parcels to the subwatershed and check that areas reconcile. | Check actual field edges and cross-boundary drainage. |
| D08 · Eligibility | The [crop screen](../pilot/land.md) retains 3,635.75 ha with mapped corn or soybean in all three years. | Verify rotations, operable units and suitability for each practice. |
| D09 · Prior use | [County ratios](../landscape/county_practices.csv) (S15) test sensitivity to excluding existing practices. | Verify field histories and distinguish renewals from new treatment. |

## What determines the mass that can change?

An outside contribution cancels in a paired difference if its **delivered**
mass is unchanged and the contributions add. If a wetland intercepts that
load or altered flow changes retention, recalculate both sides. Within a
treated field, the starting load sets the mass available for removal.

| Decision | Basis for the demonstration | What still needs evidence |
|---|---|---|
| D10 · Starting loads | [Source calculations](../sources/readme.md) compare control rates with regional runoff data. | Estimate local rates by management and site. Reserve independent observations. |
| D11 · Pathways | The [transport comparisons](../transport/readme.md) vary which pathways receive credit while conserving mass. | Mapped drainage area alone cannot establish nutrient mass fractions. |
| D12 · Runoff | Reconstruct rainfall and runoff from workbook inputs. Multiple input pairs can fit a reported total. | Identify the station, records and weather window. |
| D13 · Erosion and chemistry | Trace sediment, attached nutrients and dissolved loads separately using [PLET Appendix C](https://www.epa.gov/system/files/documents/2024-10/user-guide-oct-24-update_final_508-full.pdf) (S17). | Check local soil, slope, management and chemistry against independent data. |
| D14 · Livestock | The crop pilot excludes the two illustrative animal operations. The controls account for manure and lot area. | Verify stocking, receiving land and overlap with background loads. |
| D15 · Other sources | The [source inventory](../sources/source_scope.csv) preserves unknown terms. | Quantify untreated land, facilities, septic systems and channels for a complete budget. |
| D16 · Delivery | Test field, reach and lake losses separately. Apply each loss once. | Check connectivity, travel times and Harsha Lake retention. |
| D17 · Monitoring | The [station screen](../transport/monitoring.csv) flags the EFI and ELI discrepancy in S02. | Resolve station identity, sample methods and high-flow coverage. Hold out sites or years before fitting. |

## Which practices and uncertainties matter?

| Decision | Basis for the demonstration | What still needs evidence |
|---|---|---|
| D18 · Cover crops | [Field comparisons](../practices/field_evidence.md) distinguish tile nitrate from total nitrogen. The pilot tests an adverse shallow phosphorus effect. | Check species, establishment and the high-tillage condition for PLET phosphorus and sediment credit. |
| D19 · No-till | Dissolved and total phosphorus can change in opposite directions (S34). | Match previous tillage, residue and phosphorus forms to the field. |
| D20 · Nutrient management | Isolate rate or timing changes in the supporting evidence. | Specify existing fertilizer use, soil tests and legacy nutrients before assigning credit. |
| D21 · Combinations | Compare single practices separately. The [stacking example](../practices/stacks.md) applies later effects to remaining loads. | Verify compatible operations and their joint response. |
| D22 · Failure | Average temporary failures into expected performance before testing a threshold. | Determine whether observed effectiveness already includes failed installations. |
| D23 · Costs | [Ohio schedules](../practices/costs.md) (S45 and S46) separate resource cost from public payment for one implementation. | Verify contract terms, renewal, savings and producer costs over time. |
| D24 · Enrollment | Compare uniform, area-weighted and drainage-weighted offers. Track inclusion under each cap. | Independently test participation and whether the targeted fields export more nutrients. |
| D25 · Dependence | Vary whether loads move together across fields and effects move together across practices. | Estimate correlations and persistence before interpreting simulated frequencies as local probabilities. |
| D26 · Constraints | [Matched land and equal spending limits](../pilot/readme.md) separate practice performance from affordable area. | Choose the relevant constraint and a meaningful difference for a particular program. |
| D27 · Precision | [Independent repeats](../pilot/precision.md) estimate simulation error while preserving pairing. | Increase draws on the limiting axis for unresolved comparisons. |
| D29 · Time | Compare expected annual reductions. | Annual reliability requires an explicit sequence of weather and performance events. |
| D30 · Separation | Reuse plans across shared draws. In the reference case, field loads vary across replicates and stay fixed within each pair. | Separate persistent site variation from observation error and common shocks. |
| D31 · Contributions | Partition variation within each case, including the paired differences. | Shares depend on the chosen ranges, design and number of replicates. They cannot identify real-world causes alone. |

## D28 · Reproducibility and release review

1. **Check the calculation.** Preserve the [control file hashes](../evidence/baseline_files.csv),
   inputs, seeds and run settings. Rebuild offline and compare inventories,
   prices, mass balances, paired results and precision flags. Use the
   [revision checks](../verification.md) when a control changes.
2. **Check the evidence.** Agreement with the bundled evaluator establishes
   internal consistency. An independent PLET run with matching inputs and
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
   and scope of any authorized use in the register. This demonstration
   carries no agency approval or site-specific recommendation.
