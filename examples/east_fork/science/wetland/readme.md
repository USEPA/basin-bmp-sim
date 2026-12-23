# How much upstream load reaches the wetland?

A wetland removes only a share of the mass that enters it. These
studies fix one installation (CPS 656) per network, disable failures
and vary contact on surface and shallow routes. Deep loads bypass
the wetland. **40% removal of contacting mass** is a calculation check.
Use the [local cell comparison](#screen-pool-size-and-signed-removal)
to see how a wetland can also release phosphorus.

Run any study from the repository root with a fresh output directory.

```bash
basin-bmp-run examples/east_fork/science/wetland/benchmark/study_full.yaml outputs/benchmark_full
basin-bmp-report --diagnostics outputs/benchmark_full
basin-bmp-run examples/east_fork/science/wetland/fivemile/study_variable.yaml outputs/fivemile_variable
basin-bmp-report --diagnostics outputs/fivemile_variable
```

Each network folder contains its own inputs.

| Contact case | Benchmark | Fivemile | Fraction on eligible routes |
|---|---|---|---|
| None | [Study](benchmark/study_none.yaml) | [Study](fivemile/study_none.yaml) | 0 |
| Half | [Study](benchmark/study_half.yaml) | [Study](fivemile/study_half.yaml) | 0.5 |
| Full | [Study](benchmark/study_full.yaml) | [Study](fivemile/study_full.yaml) | 1 |
| Disconnected | [Study](benchmark/study_disconnected.yaml) | [Study](fivemile/study_disconnected.yaml) | Full except source 101 or 1322, respectively |
| Beta | — | [Study](fivemile/study_beta.yaml) | Beta with mean 0.5 and concentration 12 |
| Variable | — | [Study](fivemile/study_variable.yaml) | 20% chance of zero, otherwise beta with mean 0.625 and concentration 12 |

## Check the reporting points

In `report/decision_report.json`, negative annual change means less
export (scenario minus baseline). Use `report/diagnostics/index.json`
to find source masses in `background_pathways` and contact and bypass
in `bmp_exposure`. Detailed records are in `runs/wetland/stream.sqlite`.

## Rebuild and compare both networks

For the full set of mass ledgers or a different seed, prepare all ten
studies in a fresh directory.

```bash
python -m examples.east_fork.tools.cases wetland outputs/pools --landscapes 4 --seed 901
```

Run each row of `outputs/pools/studies.csv` using the [batch instructions](../../research/workflows.md).
Keep the inputs together. Then check the paired results.

```bash
python -m examples.east_fork.tools.cases wetland outputs/pools --collect
```

Inspect `paired_contact.csv` for the six contact assumptions. Increase
`--landscapes` during preparation for more paired draws and use `--seed`
for an independent repeat. The physical inventory stays fixed.

## Check four hectares by hand

Four one-hectare squares drain in order from 101 to 104. Per year,
each generates 25 kg total nitrogen (TN), 1.3 kg total phosphorus (TP)
and 250 kg suspended solids (TSS). The upper point is 102. The wetland
on 103 treats loads from 101–103. Parcel 104 enters only at the lower point.

| Annual mass in kg | TN | TP | TSS |
|---|---:|---:|---:|
| Upper load in every case | 50 | 2.60 | 500 |
| Baseline at the host | 75 | 3.90 | 750 |
| Baseline at the lower point | 85 | 4.42 | 700 |
| Removed at the host with full contact | 21 | 1.092 | 300 |
| Avoided at the lower point with full contact | 16.8 | 0.8736 | 180 |
| Avoided at the lower point when 101 bypasses | 11.2 | 0.5824 | 120 |

At full contact, TN removal is 75 × 70% eligible × 40% removed = 21 kg/yr.
Downstream export is 80% × (75 − 21) + 25 = 68.2 kg/yr. Disconnecting
101 leaves its load untreated. Half contact halves reductions. Zero
contact retains the cost but saves no mass.

## Trace seven whole parcels in Fivemile

The [network check](../../tools/contact.py) traces contributors to 1374
in the [statistical control](../../statistical/deterministic/parcels.gpkg).
It preserves six internal links and cuts only the final link to 1389.
All seven original parcels pass crop eligibility in Fivemile Creek
(HUC12 050902021102). These links describe modeled background loads.
Actual drainage and wetland suitability remain unverified.

| Reporting parcel | Included sources | Area (ha) |
|---|---|---:|
| Upper 1341 | 1322 and 1341 | 26.26 |
| Host 1365 | Upper branch plus 1348 and 1365 | 45.85 |
| Lower 1374 | Host catchment plus 1358, 1367 and 1374 | 106.11 |

**Do not sum these overlapping totals.** The [pilot](../../fivemile/pilot/readme.md)
uses crop pieces without links. Here its load curves apply to whole
parcels, including the wetland footprint. The first of four variable-contact
maps gives 93.398 kg/yr less TN at 1374.

Only parcel 1365 qualifies. Strategy seed 1 places a 2.399 ha pool
on this 10.044 ha host. Pool area × (1 + catchment ratio) covers
45.85 ha. All four contributors have design fraction one. This area
check cannot establish hydraulic capacity.

[FY 2025 light planting](../../practices/structural_costs.md) costs
$11,715.99 per pool acre, or **$69,453.51 once**. Other works, operation,
maintenance and land are excluded. For earthwork alone use `--scenario 12`,
for dense planting `--scenario 1`. Match scenarios at preparation and
collection. All three cover the same four parcels.

## Change only contact

Each map fixes rates by parcel and pollutant. TN and TP split 30% surface,
40% shallow and 30% deep. TSS stays on the surface. Contact varies by
source and route but applies across pollutants. Exclude deep mass from the
contact denominator. Using a net field efficiency here could count bypass twice.

Half, beta and variable cases all average 50% contact in expectation
(0.8 × 0.625 = 0.5). `paired_contact.csv` divides total exposed mass
by total design mass across maps per pollutant. Small samples and
different positive distributions can shift the observed shares. Bypassed
mass remains in the residual. The model simulates neither storm routing
nor observed bypass frequencies.

Delivery is one to upper and host points. Below the host, apply 0.8 to
TN and TP and 0.6 to TSS coming from the host catchment. Later tributaries
pass in full. Their loads cancel from absolute differences only if additive
and unchanged. They still affect percentage reductions.

## Audit the retained results

Find benchmark tables in `outputs/pools/benchmark/` and Fivemile tables
in `outputs/pools/`. Join on exact landscape seeds stored as integers or text.

| File | Check |
|---|---|
| `installation.csv` | Reconcile pool area, contributing area and one-time cost. |
| `sites.csv` | Trace each source to the relevant reporting points. |
| `background_pathways.csv` | Check rate times hectares against kg/yr. One copy is saved after verifying identical masses across cases. |
| `routes.csv` | Inspect each source, host, pathway and pollutant. Eligible mass equals outside-design plus design mass. Design mass equals contacted plus bypassed mass. Residual plus removed equals eligible mass. |
| `contact.csv` | Reconcile design and deep loads at the host. Inspect untreated inputs entering below the host. |
| `outcomes.csv` | Subtract scenario export from baseline export. Verify zero change above the host and apply downstream delivery once. The inventory cost repeats across rows and must be counted once. |

The [collector](../../tools/contact.py) checks contributors, cost, inventory,
paired loads and mass balance against each `runs/wetland` folder.

## Screen pool size and signed removal

Across 1,052 days the [monitored cell](../../empirical/response/cell_audit.md)
received 20.92% of system TP and retained 6.58% of that, or **1.38% of inlet
TP**. The [cell-only study](../../empirical/cases/cell_mass.yaml) avoids 1.31
kg TP/yr at the host versus 12.53 under variable contact. Both contact
and removal changed. Adding detention losses that include cell inflow
would double count.

In `cell_screen.csv`, average across Fivemile maps for one pool size,
year and pollutant. Each row repeats the one-time gross price.

[Table 3 of Nietch et al.](https://pmc.ncbi.nlm.nih.gov/articles/PMC11235211/)
lists a 0.8 ha **system** draining 45 ha and intercepting 208,271 m³/yr
in the modeled water balance. This fourth [candidate](../../practices/wetland_candidates.csv)
has a similar drainage area to the 45.85 ha host catchment. Use it only
as a size and flow comparison. The example does not place that site on
parcel 1365. Assume a wetted pool of half or all the system and an
illustrative active depth of 0.5 m. Neither quantity was observed here.

| Pool | Light planting gross cost | Nominal days using 2015 flow share | Nominal days using 2016 flow share |
|---|---:|---:|---:|
| 0.40 ha | $11,580.34 | 14.1 | 12.4 |
| 0.80 ha | $23,160.67 | 28.1 | 24.7 |

Nominal days = 365 × volume (m³) ÷ (208,271 × [annual water fraction
reaching the cell](../../empirical/response/cell_balance.csv)).
Tenfold flow cuts that time to one tenth. Storage, overflow and flow
timing need site data. Both pool sizes use the same mass transfer
fractions. No removal curve relates volume to retention.

| Year supplying inlet share and coefficient | TP entering cell / system TP | Cell TP retained | TP avoided with unchanged sources | TP avoided with footprint retirement |
|---|---:|---:|---:|---:|
| 2015 | 21.63% | 1.65% | +0.34 | +2.59 |
| 2016 | 23.88% | −1.26% | −0.29 | +1.98 |

The final columns show mean host kg/yr over four maps. Retirement
displaces the host parcel's production on 0.8 ha at its uniform rate,
with no replacement load. Subtract that mass before applying contact
and signed retention, then add the displaced mass once to avoided
export. In 2016 retiring land more than offsets the cell's release.
Apply downstream delivery once. Check actual displacement, new sources,
land cost and site feasibility before using either bound.

For the [holdout check](../../empirical/response/cell_temporal_check.csv)
fit the 2015 cell coefficient alone and multiply by 2016 cell inflow.
Predicted TP removal is +0.70 kg, compared with −0.54 kg in the 2016
balance. Only after that comparison use 2016 as a separate retrospective
scenario. The all-period coefficient includes both years and cannot
support this test.

## What evidence would support a local estimate?

[NRCS national CPS 656, July 2022, pp. 1–3](https://www.nrcs.usda.gov/sites/default/files/2022-09/Constructed_Wetland_656_NHCP_CPS_2020.pdf)
discusses hydraulic residence time and excess-flow bypass. It motivates
checking contact separately. Obtain local design guidance, surveyed
drainage, capture and overflow volumes, and paired inflow and outflow
loads before assigning site values.

[Anderson et al. (2024)](https://doi.org/10.3389/fenvs.2024.1416018)
compared wetland nitrate removal with successive downstream loads in
Iowa. Their study illustrates why the reporting point matters. Its
seasonal nitrate observations cannot supply annual East Fork TN, TP or
TSS effects, bypass probabilities or delivery coefficients.
