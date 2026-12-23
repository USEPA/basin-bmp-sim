# How much of a BMP benefit reaches the reporting point?

Cover crops on ten whole parcels avoid **45.71 kg of total phosphorus
(TP) per year** in the statistical control. Restricting treatment to
mapped crops gives 36.86 kg/yr at the field edge. Applying a regional
transfer to that crop benefit gives 14.40 kg/yr at a hypothetical outlet.
These are separate model estimates. None measures a river station change.

## Run the comparison

Run offline from the repository root after [installation](../../../readme.md#install)
using a fresh directory. The [control inputs](../evidence/baseline_files.csv)
stay unchanged. Expect 143 parcels with under 75% of area in their
assigned subwatershed (HUC).

```bash
python -m examples.east_fork.tools.cases transport outputs/transport
```

Run the 10 whole-parcel and 24 crop studies in `outputs/transport/studies.csv`
with `basin-bmp-run` using the [batch instructions](../research/workflows.md#sources-matched-inventories-and-delivery)
and `root=outputs/transport`. Keep inputs fixed until collection. Retained
records are under `whole/` and `crop_studies/runs/`.

```bash
python -m examples.east_fork.tools.cases transport outputs/transport --collect
```

Start with `tile_comparison.csv` and `benefits.csv`. Positive avoided
kg/yr means less export. Keep HUC12 codes as text. See the
[standalone guide](../science/transport/readme.md) for one case or run
`python -m pytest examples/east_fork/tests/test_delivery.py` for regression checks.

## D01 and D15 · Which sources need to be represented?

Adding an unchanged tributary to both scenarios leaves absolute benefits
unchanged. Reducing 100 to 80 kg/yr saves 20 kg/yr. Add 900 kg/yr to both
and the saving stays 20 kg/yr, while the percentage falls from 20% to 2%.
The [paired test](../tests/test_delivery.py) checks both transfer stages,
three pollutants and two seeds. Halving passage of the affected mass
halves the benefit.

Coverage of 38.03% limits treatment opportunities. For a fixed plan with
unchanged costs, no area scaling is needed for avoided mass, cost per kg
or a fixed kg/yr target **if outside loads remain additive and unchanged
at the endpoint**. Revisit that assumption for wetlands treating outside
sources, altered flows, shared capacity or nonlinear retention. Basin
percentages need the full baseline. Concentration and compliance also
need flow, timing and source data.

## D08 and D11 · What land is exposed?

The [reader](../tools/delivery.py) checks the [first matched draw](../tools/enrollment.py)
against `inventories.json`. No-till (329), cover crops (340) and nutrient
management (590) use the same ten fields in order. These examples
impose no budget and cannot establish farmer choices.

Base seed 1234, deterministic inputs, no failures and parcel background
loads isolate treatment. Existing practices are unknown. Check
[source assumptions](../sources/readme.md) before crediting a new BMP.

| Geographic denominator | Total area (ha) | Predicted tile overlap (ha) | Share |
|---|---:|---:|---:|
| Full mapped domain | 129,457.25 | 11,650.60 | 9.00% |
| Cultivated pixels on eligible hosts | 40,405.05 | 9,182.58 | 22.73% |
| Cultivated pixels on the ten selected hosts | 162.00 | 25.42 | 15.69% |

The Fivemile tile overlap is 437.50 of 4,164.83 cultivated ha (10.50%)
before requiring repeated corn or soybeans.

Whole fields cover 200.92 ha. Statistical crop studies split
[Annual NLCD 2024 class 82](../landscape/readme.md) into 21 disjoint
units by host, HUC and tile overlap. HUC summaries and the PLET crop
sensitivity allocate whole-field benefits proportionally by area, assuming
uniform response within each host. Neither screen verifies suitability
or new adoption. Price only the footprint actually treated.

### How the tile screen works

[AgTile-US v1](https://doi.org/10.6084/m9.figshare.11825742.v1) (S42)
predicts where tile is likely in 2017. [Valayamkunnath et al. (2020)](https://doi.org/10.1038/s41597-020-00596-x)
(S43) combine county totals with land cover, drainage properties and slope.
The map does not verify installation, connectivity or flow on a parcel.
A zero identifies an unflagged cell. Keep the existing split there as a
control. The date mismatch with 2024 land cover adds uncertainty.

Use the [native window](source.json) for archive, checksums, projection,
pixel offsets and attribution. Read TIFF band 1 with Rasterio, preserving
zeros and ones. Trace flagged 30 m cells before projecting to EPSG:32617.
Intersect HUCs and eligible crop pieces separately. This avoids assuming
grid alignment or classifying entire fields from one intersected pixel.

[Ohio EPA's final October 2026 TMDL, §2.4 and Figure 3](https://dam.assets.ohio.gov/image/upload/epa.ohio.gov/Portals/35/tmdl/2026/Final_East_Fork_Little_Miami_River_TMDL_Report.pdf#page=24)
(S44) reports 8.7% coverage from the same map and warns of possible
overestimation on Clermont soils. Our 9.00% uses a different overlay,
so agreement would provide no independent validation. The tile discussion
uses suffixes 1004 and 1005 for Headwaters Dodson and Anthony Run.
Assessment tables and polygons use 1003 and 1004 respectively. Check
names and geometry before joining. Our overlay uses only polygons.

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

Each [transfer](../tools/delivery.py) starts at the cultivated field edge.
**Do not multiply the rows.** Regional estimates already include some
channel transport. No case identifies a local field-to-stream ratio.

| Cover crop TP experiment | Annual avoided TP (kg) | Location and condition |
|---|---:|---|
| Statistical reference on mapped crops | 36.86 | Field edge with original pathway split |
| Regional reduction ratio | 14.40 | HUC8 outlet analogue, before further river routing |
| One day in a small stream | 22.04 | Hypothetical reach exit with complete entry |
| Harsha Lake alone | 24.69 | Dam release from upstream portion only |
| Harsha plus bypass | 34.53 | Hypothetical downstream sum with all other passage set to one |

**Regional changes.** For region 0509, divide the modeled reduction
at HUC8 outlets by the reduction leaving fields. S38 Tables 44–45 give
3,129/5,000 for N, Tables 48–49 give 594/1,520 for P and Tables 40–41
give 449/1,170 for sediment. Use matching units and reductions.
Appendix B cropped acres differ from Chapter 7 reporting areas.

These ratios compare 2003–06 practices with no conservation under
1960–2006 weather. A single practice may change the mix of soluble
and attached mass (Chapter 7, Figure 79). Only the control split
isolates delivery. Other rows also change pathways.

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

The [HUC area comparison](../delivery.md) applies the PLET guide
(S17, Appendix C, Eq. 23) once to gross sheet and rill erosion and its
attached nutrients. Runoff chemistry and the infiltration proxy stay
fixed. Both external factors stay at one. Further CEAP or stream
adjustments could count the same loss twice.

Prorating whole-field effects to mapped crops gives a drop in cover
crop TP benefit from 57.45 to 13.46 kg/yr. The [PLET coefficients](../plet_rusle/deterministic/bmp_efficiency.csv)
apply to runoff and attached TP, exclude subsurface response and assume
high tillage for cover crop TP and sediment. Verify tillage locally.
The statistical comparison uses different baselines and coefficients.
Agreement alone cannot validate either model.

## D17 · Monitoring and output checks

Use `huc_screen.csv` to identify leads for field verification. The
[station crosswalk](monitoring.csv) transcribes Ohio EPA's 2024 model
tuning sites (S02, Table 8, p. 41). For Fivemile, Table 8 gives EFI
and Figure 13's caption says ELI. Check station coordinates and drainage
boundaries before resolving the discrepancy. CLC appears twice, and
partial watersheds need particular care. Records used for tuning that
model cannot independently validate it.

The [monitoring study](../monitoring/readme.md) pairs 2012 Blue Sky Park
Road samples by date. The [boundary comparison](../empirical/boundaries/readme.md)
separates 46.38% local coverage from 56.26% across contributing assessment
units. Six concentration pairs without flow cannot verify annual mass.
A cumulative daily TMDL allocation includes other sources. Multiplying
by 365 cannot establish a target for new crop benefits.

Match drainage area, period, flow, constituent form, methods and high-flow
coverage. Reserve independent sites or years. See [source guide](../evidence/source_guide.csv)
S05 and S07–S11 for data leads and S26–S27 for methods. Outlet 1 remains
an accounting point without a fitted river, lake or station response.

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
