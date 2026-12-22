# How much of a BMP benefit reaches the reporting point?

Start with the **change attributable to new treatment**. On the same ten
East Fork parcels, the statistical cover crop control avoids 45.71 kg of
total phosphorus (TP) per year. Restricting the credit to mapped cultivated
land gives 36.86 kg/yr. A regional field-to-watershed transfer gives
14.40 kg/yr for that same cultivated footprint. Each number answers a
different question. None estimates a measured change at a river station.

## Run the comparison

From the repository root after [installation](../../../readme.md#install),
choose a fresh directory. The experiment runs offline and takes several
minutes. It reads the [four-study control inputs](../evidence/baseline_files.csv)
without editing them. The usual warning flags 143 dominant HUC assignments
below 75% in the full domain.

```bash
python -m examples.east_fork.tools.cases transport outputs/transport
```

Preparation writes 10 whole-host and 24 statistical crop study definitions.
Run each row of `outputs/transport/studies.csv` with `basin-bmp-run`.
Use the [batch instructions](../research/workflows.md#sources-matched-inventories-and-delivery)
with `root=outputs/transport`. The framework retains inventories, paired
values, placement effects and diagnostics under `whole/` and
`crop_studies/runs/`. Keep the input and output directories in place.
After all studies finish, collect their verified results.

```bash
python -m examples.east_fork.tools.cases transport outputs/transport --collect
```

To inspect one case in isolation, see the
[standalone study guide](../science/transport/readme.md). To repeat the
full comparison with regression checks, run
`python -m pytest examples/east_fork/tests/test_delivery.py`.

Start with `tile_comparison.csv` and `benefits.csv`. A
positive change in these tables means **less mass exported**. Use kg/yr
unless the column indicates a different unit. Numbers below are rounded
for reproducibility. Keep HUC12 identifiers as text.

## D01 and D15 · Which sources need to be represented?

Compare the continuation of existing management with the same land after
additional treatment. If other sources deliver U kg/yr in both members of
a pair, the avoided mass is `(baseline + U) − (treated + U)`. It equals
`baseline − treated`, even if U varies between pairs. With 100 kg/yr at
baseline and 80 after treatment the reduction is 20 kg/yr. Adding 900
unchanged kg/yr to both gives the same reduction, but changes the percentage
from 20% to 2%.

The [paired evaluator test](../tests/test_delivery.py)
adds an independent untreated tributary under two seeds. It checks both
delivery stages for all three pollutants. An unchanged delivered load
cancels. Halving the passage of the affected load halves the benefit.

Use the 38.03% source coverage to describe the search area and omitted
opportunities. No area expansion is needed for the absolute effect of a
specified plan. This reasoning also applies to cost per kg and attainment
of a fixed kg/yr target when costs and interventions stay the same. It
requires additive transport and the same external contribution **at the
endpoint**. Revisit the boundary for wetlands intercepting external loads,
altered flows, shared treatment capacity or nonlinear retention. A basin-wide
percentage requires a matching total baseline. Predictions of concentrations
or compliance need additional flow, timing and source information.

## D08 and D11 · What land is exposed?

The [transport reader](../tools/delivery.py) verifies the first
[matched inventory draw](../tools/enrollment.py) for
no-till (329), cover crops (340) and nutrient management (590). Each has
the same ten distinct hosts in the same order. Ten is the existing
reproducibility example, too small for inference about farmer choices.
Use the saved `inventories.json` for identity. Prices are carried along
without imposing a budget or drawing an economic conclusion.

Use deterministic science, base seed 1234, no failure and only parcel
background loads. The statistical baseline rates describe annual field export
under assumed starting management. Actual antecedent practices remain
unknown. Use the [source comparison](../sources/readme.md) before transferring
a managed baseline or crediting an additional BMP.

| Geographic denominator | Total area (ha) | Predicted tile overlap (ha) | Share |
|---|---:|---:|---:|
| Full mapped domain | 129,457.25 | 11,650.60 | 9.00% |
| Cultivated pixels on eligible hosts | 40,405.05 | 9,182.58 | 22.73% |
| Cultivated pixels on the ten selected hosts | 162.00 | 25.42 | 15.69% |

In the Fivemile pilot area, 437.50 of 4,164.83 eligible cultivated
hectares overlap the tile map (10.50%). This is the broader crop screen,
before selecting repeated corn and soybean pixels.

The whole-host design treats 200.92 ha. The separate statistical crop
studies treat only [Annual NLCD 2024 class 82](../landscape/readme.md)
on eligible land. They use 21 disjoint units defined by host, HUC and tile
overlap. Whole-host summaries by HUC and the PLET crop-area sensitivity
allocate each host's recorded effect in proportion to intersected hectares.
This assumes uniform response within a host. Keep the whole-host prices
and crop-study estimates separate.
Neither a dominant class nor a cultivated pixel establishes suitability
or new adoption. A partially treated inventory would need consistent
physical design and pricing.

### How the tile screen works

[AgTile-US v1](https://doi.org/10.6084/m9.figshare.11825742.v1) (S42)
predicts where tile is likely in 2017. [Valayamkunnath et al. (2020)](https://doi.org/10.1038/s41597-020-00596-x)
(S43) combine county totals with land cover, drainage properties and slope.
The map does not verify installation, connectivity or flow on a parcel.
A zero identifies an unflagged cell. Keep the existing split there as a
control. The date mismatch with 2024 land cover adds uncertainty.

The [native window](source.json) records the archive, checksums, CRS,
pixel offsets and attribution. Read that window from band 1 of the named
TIFF with Rasterio, retaining zeros and ones. The distributed subset is
losslessly compressed. Trace flagged 30 m cells in the native grid, project
their edges into EPSG:32617, then intersect the HUC polygons and eligible
crop pieces independently. This avoids assuming that two 30 m grids align
or marking a whole parcel tiled after one cell intersects.

[Ohio EPA's final October 2026 TMDL, §2.4 and Figure 3](https://dam.assets.ohio.gov/image/upload/epa.ohio.gov/Portals/35/tmdl/2026/Final_East_Fork_Little_Miami_River_TMDL_Report.pdf#page=24)
(S44) gives 8.7% of watershed land using the same underlying map and cautions
about overestimation on Clermont soils. The 9.00% above uses our own boundary
and overlay. This comparison cannot independently validate the map. The
tile discussion uses suffixes 1004 and 1005 for Headwaters Dodson and Anthony
Run. The report's assessment tables and the input polygons use 1003 and
1004 respectively. Match names and geometry before joining any records.
The calculation uses polygon intersections with no imported HUC percentages.

**Attribution.** P. Valayamkunnath, M. Barlage, F. Chen, D. Gochis and
K. Franz (2020), AgTile-US v1, [Figshare](https://figshare.com/articles/dataset/AgTile-US/11825742),
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Changes include
geographic subsetting, lossless re-encoding, intersection and aggregation
for the figure. The overlay and its interpretation are specific to this demonstration.

## D11 · Which pathway carries the mass?

The [statistical control](../statistical/pathways.md) assigns 30%, 40% and
30% of each nutrient to surface, shallow subsurface and deep subsurface
flow. Sediment remains entirely at the surface. Hold annual mass fixed at
25 kg TN, 1.30 kg TP and 250 kg TSS per hectare. The annual model applies the
[signed efficiencies](../statistical/deterministic/bmp_efficiency.csv).
The reported pathway masses come from its exposure diagnostics.
Each sensitivity changes just one pollutant on the selected hosts.
Unchanged pollutants appear once in the reference rows.

### Nitrogen

[USDA NRCS's Ohio–Tennessee CEAP assessment](https://www.nrcs.usda.gov/publications/ceap-crop-2012-OH-TN-RiverBasin-full.pdf)
(S38, Appendix B, Table B2, column 0509) models 13.9 lb/ac/yr in surface
loss including sediment and 15.5 in combined subsurface flow. Dividing
13.9 by their sum gives **47.28% surface** for waterborne nitrogen. Air
losses fall outside this denominator. The ratio transfers a regional
model result without replacing the local control's total. It leaves the
shallow versus deep split unresolved. The combined subsurface category
includes more than tile flow.

| Allocation on the same 162.00 cultivated ha | No-till | Cover crop | Nutrient management |
|---|---:|---:|---:|
| Control, kg TN/yr | 324 | 1,458 | 1,438 |
| CEAP surface, preserve shallow to deep ratio of 4 to 3 | 394 | 1,448 | 1,383 |
| CEAP surface, all remaining N shallow | 394 | 1,631 | 1,429 |
| CEAP surface, all remaining N deep | 394 | 1,204 | 1,322 |

The last two rows isolate the consequence of the unknown split. With
these illustrative efficiencies, the preferred practice switches between
cover crops and nutrient management. The break-even shallow share of the
subsurface load is about 37%. If q denotes that share, the difference in
efficiency is proportional to
`13.9 × 0.05 + 15.5 × (0.05q − 0.10(1 − q))`. No probability attaches
to either limiting case. The separate `no_deep_kg_yr` column retains the
original mass partition while giving the deep reduction zero credit at
the endpoint. This tests connectivity separately from source allocation.

### Phosphorus

[Pease et al. (2018)](https://www.sciencedirect.com/science/article/pii/S0380133017301934)
(S37) report a 69 ± 27% subsurface share of annual TP at 38 artificially
drained Ohio fields. Use 42%, 69% and 96% as contrasts, with the rest
at the surface. Represent measured drainage through the model's shallow
path as an explicit proxy. These fractions refer to **pollutant mass on
drained land**. They cannot establish tile acreage or deep groundwater
export. The separate `tile_reserve` case sets aside the control's 30% deep
share and divides only the remaining 70% between surface and drainage.
Measured water depths from [ECB-WQ](../sources/readme.md) cannot substitute
for TP shares.

| No-till sensitivity, kg TP/yr avoided | 42% | 69% | 96% |
|---|---:|---:|---:|
| Drainage proxy across all mapped crop hectares | 56.65 | 25.38 | −5.90 |
| Drainage proxy on AgTile-US overlap only | 33.04 | 28.13 | 23.22 |

For example, 96% gives a signed no-till efficiency of
`0.04 × 0.50 + 0.96 × (−0.05) = −0.028`. The control efficiency is
0.136. Applying the former to 25.42 ha and the latter to the other
136.58 ha changes the sign relative to assuming every hectare drains
through tile. Both cases use the same illustrative efficiencies.
They cannot establish whether no-till would increase TP at an actual site.

## D16 · How far does the reduction travel?

The [delivery studies](../tools/delivery.py)
use **separate experiments**. Start each statistical transfer at the
cultivated field edge. Do not multiply the rows together. A regional
field-to-HUC8 comparison already includes some channel transport. None
of these experiments identifies a unique local field-to-stream ratio.

| Cover crop TP experiment | Annual avoided TP (kg) | Location and condition |
|---|---:|---|
| Statistical reference on mapped crops | 36.86 | Field edge with original pathway split |
| Regional reduction ratio | 14.40 | HUC8 outlet analogue, before further river routing |
| One day in a small stream | 22.04 | Hypothetical reach exit with complete entry |
| Harsha Lake alone | 24.69 | Dam release from upstream portion only |
| Harsha plus bypass | 34.53 | Hypothetical downstream sum with all other passage set to one |

**Regional changes.** Use the reduction columns for region 0509 in
S38 Tables 44–45 (N), 48–49 (P) and 40–41 (sediment). Divide the modeled
benefit delivered to HUC8 outlets by that leaving fields. This gives
3,129/5,000 for N, 594/1,520 for P and 449/1,170 for sediment. Like units
cancel within each ratio. Ratios of baseline loads would answer a different
question. These historical simulations compare a mix of 2003–06 practices
against no conservation under 1960–2006 weather. Transferring the average
change to a single practice assumes comparable transport of the affected
mass. Soluble and attached forms can differ. See Chapter 7, Figure 79.
The control row isolates delivery. Applying the same ratios to the
other rows combines two assumptions. The Appendix B cropped acres and
Chapter 7 reporting areas serve different purposes.

**Stream transit.** [USGS Midwest SPARROW](https://pubs.usgs.gov/sir/2019/5114/sir20195114.pdf)
(S40, Tables 5, 7 and 9) supplies regional loss rates for reaches with
mean flow below 1.4 m³/s. Pass a fraction `exp(−k × days)` using 0.375,
0.514 and 0.918 per day for TN, TP and suspended sediment. One day
shows the effect per unit of travel time. East Fork travel times and
reach-specific flows remain unknown.

**Reservoir passage.** The [Ohio EPA preliminary report](https://dam.assets.ohio.gov/image/upload/epa.ohio.gov/Portals/35/tmdl/EastForkLMR_PMR_Final.pdf#page=8)
(S02, Table 1 and Figure 3) identifies 11 complete HUC12s in the Harsha
drinking-water assessment. Screen six others as bypass. In 050902021203
only Ulrey, Back and Slabcamp runs contribute. Route this mixed unit both
ways pending a finer delineation. No selected host intersects that unit,
so the two rows coincide here. A synthetic test exercises both alternatives.
Use actual parcel pieces for this screen while retaining the dominant
HUC's source forcing. A planning boundary cannot confirm flow paths.

As a scale check, the 11 upstream polygons sum to 84,112.13 ha. With the
entire mixed unit they cover 93,119.15 ha. The historical Harsha drainage
area of 342 square miles (S39) is about 88,578 ha and falls between them.
That check cannot locate the divide inside the mixed unit. Using the same
lake factor on all 18 HUCs would attenuate downstream sources as well.

[USGS Open-File Report 84-249](https://pubs.usgs.gov/of/1984/0249/report.pdf#page=38)
(S39, Table 6 and Harsha profile) gives 2,160 summer-pool acres and annual
inflow of 264,460 acre-feet. Approximate steady outflow by that historic
inflow for this sensitivity only. Hydraulic loading equals
`264460 × 0.3048 / 2160 = 37.32 m/yr`. Use the
[SPARROW equation](https://pubs.usgs.gov/tm/2006/tm6b3/PDF/tm6b3_part2.pdf#page=25)
(S41, p. 147), `passage = 1 / (1 + v / hydraulic loading)`. The regional
S40 central coefficients give 91.75% passage for TN, 91.40% for TP and
54.31% for suspended sediment. Apply this linear approximation to the
inlet change. For TP, 27.01 kg/yr at the inlet becomes 24.69 at the dam.
Add 9.84 bypassing the lake only for a downstream comparison.

The [input table](transport_inputs.csv) also gives the regional 90%
coefficient limits. They illustrate coefficient uncertainty alone.
Local prediction would require pool levels, release and withdrawal data,
storage changes, internal recycling and delayed responses. Neither those
limits nor the other cases are prediction intervals. CEAP sediment and
SPARROW suspended sediment are sensitivity proxies for modeled TSS.
[USGS method comparison](https://pubs.usgs.gov/publication/wri004191) (S27)
explains why sample methods matter.

### What changes in PLET/RUSLE?

The [HUC area comparison](../delivery.md) uses the workbook drainage
areas and the EPA PLET guide (S17, Appendix C, Eq. 23). Reconstruct
runoff chemistry, eroded soil, its attached nutrients and the infiltration
proxy separately. Apply the internal ratio once to gross sheet and rill
erosion and carry the same change to its attached mass. Leave other
chemistry unchanged. Both external delivery steps stay at one. The HUC
sensitivity already includes transport of sediment to that boundary.
Applying the CEAP or reach factor here could count the same loss twice.

Allocating whole-host effects to mapped crop hectares gives a decline in the cover crop TP benefit from
57.45 to 13.46 kg/yr when internal sediment delivery changes. The surface
efficiency applies to both runoff and attached TP. Zero subsurface response
in the [PLET table](../plet_rusle/deterministic/bmp_efficiency.csv) is a
model restriction. Its cover crop TP and sediment entries assume high
tillage. The demonstration cannot verify that condition. The statistical
and PLET comparisons use different baseline definitions and efficiencies.
Agreement of two numbers would not validate either model.

## D17 · Monitoring and output checks

Use `huc_screen.csv` to identify leads for field verification. The
[station crosswalk](monitoring.csv) transcribes Ohio EPA's 2024 model
tuning sites (S02, Table 8, p. 41). For Fivemile, Table 8 gives EFI
and Figure 13's caption says ELI. Check station coordinates and drainage
boundaries before resolving the discrepancy. CLC appears twice, and
partial watersheds need particular care. Records used for tuning that
model cannot independently validate it.

The [Fivemile monitoring study](../monitoring/readme.md) pairs the
2012 Blue Sky Park Road samples by date and shows how a provisional
reporting boundary changes the estimated benefits of cover crops.
The [boundary comparison](../empirical/boundaries/readme.md) distinguishes
the 46.38% local parcel coverage from 56.26% across the contributing
assessment units. The six concentration pairs have no matched flow here.
They cannot verify annual delivered mass. A cumulative daily TMDL allocation
also includes other sources. Multiplying it by 365 would give the wrong
target for an incremental crop reduction.

For a monitoring comparison match contributing area, reporting period,
flow, constituent form, laboratory methods and high-flow coverage. Keep
independent sites or years for evaluation. Use [source guide](../evidence/source_guide.csv)
entries S05 and S07–S11 for leads and S26–S27 for load and sample methods.
Outlet 1 remains an accounting location. The defensible numerical claims
here are paired model changes under specified inputs. No fitted local
river, lake or station response is claimed.

| Output | How to read it |
|---|---|
| `ef4_area.csv` | [Separate 20-placement comparison](../delivery.md#compare-two-huc-area-sources) of mapped and workbook drainage areas and tillage credit. |
| `evaluator.csv` | Represented-source baseline, scenario and avoided mass from the retained change at outlet 1, with the inventory hash and evaluation seed. |
| `host_impacts.csv`, `components.csv` | Model changes by placement and exposure diagnostics by pathway on the treated hosts. The PLET surface split is a diagnostic allocation. |
| `pathway_inputs.csv`, `factors.csv` | Exposure rates and separate transfers, including units and table identifiers. |
| `selected_fields.csv`, `huc_screen.csv` | Split parcel areas and all 18 subwatersheds. Sum piece areas, never repeated whole-host area. |
| `by_huc.csv`, `benefits.csv` | Signed reductions by intersection HUC and summed once. Tile overlap is a subset of crop area. |
| `tile_comparison.csv` | Apply alternative TP rates to every cropped hectare or substitute only the flagged portion. |
| `transfers.csv`, `harsha.csv` | Separate statistical transfer comparisons. Harsha starts from the control split. |
