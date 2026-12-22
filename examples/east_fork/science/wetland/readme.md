# How much upstream load reaches the wetland?

Each study uses the packaged inventory generator and statistical annual model.
The same strategy seed generates one connected CPS 656 installation per network.
Only contact changes between cases. Run any study independently from the repository
root after installation, using a fresh output directory.

```bash
basin-bmp-run examples/east_fork/science/wetland/benchmark/study_full.yaml outputs/benchmark_full
basin-bmp-report --diagnostics outputs/benchmark_full
basin-bmp-run examples/east_fork/science/wetland/fivemile/study_variable.yaml outputs/fivemile_variable
basin-bmp-report --diagnostics outputs/fivemile_variable
```

Each network folder is self-contained. Choose a `study_<case>.yaml` file below.
The 40% removal fraction is an arithmetic check. See the
[local sensitivity](#screen-pool-size-and-signed-removal) before
interpreting it as a siting example. Deep subsurface loads bypass treatment.
The failure probability is zero.

| Contact case | Benchmark | Fivemile | Fraction on eligible routes |
|---|---|---|---|
| None | [Study](benchmark/study_none.yaml) | [Study](fivemile/study_none.yaml) | 0 |
| Half | [Study](benchmark/study_half.yaml) | [Study](fivemile/study_half.yaml) | 0.5 |
| Full | [Study](benchmark/study_full.yaml) | [Study](fivemile/study_full.yaml) | 1 |
| Disconnected | [Study](benchmark/study_disconnected.yaml) | [Study](fivemile/study_disconnected.yaml) | Full except source 101 or 1322, respectively |
| Beta | — | [Study](fivemile/study_beta.yaml) | Beta with mean 0.5 and concentration 12 |
| Variable | — | [Study](fivemile/study_variable.yaml) | 20% chance of zero, otherwise beta with mean 0.625 and concentration 12 |

## Check the reporting points

Read `report/decision_report.json` for annual exports. Change equals scenario
minus baseline, so a negative change means less export. The diagnostic index
at `report/diagnostics/index.json` identifies the source masses in
`background_pathways` and the contact and bypass records in `bmp_exposure`.
The study retains detailed records in `runs/wetland/stream.sqlite`.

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

Four one-hectare squares drain in order from 101 to 104. Read the upper
load at 102, place the wetland on 103 and read the lower load at 104.
Each hectare generates 25 kg of total nitrogen (TN), 1.3 kg of total
phosphorus (TP) and 250 kg of suspended solids (TSS) per year. The
wetland design includes 101, 102 and 103. The fourth hectare contributes
only to the lower total.

| Annual mass in kg | TN | TP | TSS |
|---|---:|---:|---:|
| Upper load in every case | 50 | 2.60 | 500 |
| Baseline at the host | 75 | 3.90 | 750 |
| Baseline at the lower point | 85 | 4.42 | 700 |
| Removed at the host with full contact | 21 | 1.092 | 300 |
| Avoided at the lower point with full contact | 16.8 | 0.8736 | 180 |
| Avoided at the lower point when 101 bypasses | 11.2 | 0.5824 | 120 |

For TN, 70% of 75 kg/yr is eligible for contact. Full contact removes
40% of 52.5, or 21 kg/yr. The lower point receives 80% of the remaining
54 plus its local 25, or 68.2 kg/yr. Disconnecting 101 leaves its mass
in the stream and removes the credit on that hectare. Half contact
halves each full-contact reduction. Zero contact leaves every export at
its baseline while the wetland still costs money.

## Trace seven whole parcels in Fivemile

The [network check](../../tools/contact.py)
traces every contributor to parcel 1374 through the full statistical
[control](../../statistical/deterministic/parcels.gpkg) before screening the
result. It verifies the six internal links and the original outgoing
link to 1389. Only that last link is cut. All seven parcels lie within
Fivemile Creek (HUC12 050902021102) according to the control, pass its
crop eligibility screen and retain their original polygons. This study
uses only parcel background loads. These are modeled links and
accounting points. Field drainage and wetland suitability remain unverified.

| Reporting parcel | Included sources | Area (ha) |
|---|---|---:|
| Upper 1341 | 1322 and 1341 | 26.26 |
| Host 1365 | Upper branch plus 1348 and 1365 | 45.85 |
| Lower 1374 | Host catchment plus 1358, 1367 and 1374 | 106.11 |

The points overlap. Never add their totals. The topology allows a
two-link source, a second branch at the host and untreated tributaries
below it. The [crop-only pilot](../../fivemile/pilot/readme.md) has no such links.
The model applies the pilot's load curves to **whole parcel areas**,
including the wetland footprint. It makes no land-conversion adjustment. In the published
variable-contact study, the first of four paired landscapes shows
93.398 kg/yr less nitrogen at 1374.

Only the designated host is eligible for CPS 656. One physical draw
with strategy seed 1 gives a 2.399 ha wetland within the 10.044 ha host. We check
that the area times one plus the saved catchment ratio covers all
45.85 ha and that each contributing parcel has a design fraction of one.
This checks area coverage only. Hydraulic capacity requires site data.
For pricing, treat the modeled footprint as the pool. The [FY 2025
light planting scenario](../../practices/structural_costs.md) assigns
$11,715.99 per pool acre, or $69,453.51 once for the connected wetland.
The estimate excludes other works, operation, maintenance and land.
Use `--scenario 12` for earthwork alone or `--scenario 1` for dense
planting. Specify the same scenario during preparation and collection.
All three options retain the same four contributing parcels.

## Change only contact

Each landscape draws a persistent aggregate load per parcel and pollutant.
TN and TP use 30% surface, 40% shallow subsurface and 30% deep subsurface.
TSS uses surface flow only. Only the surface and shallow masses can reach
treatment. Each source and pathway shares its contact fraction across
pollutants. Deep mass stays outside the contact denominator. Failure
probability is zero. For each kilogram that contacts treatment we assume
0.40 kg removed for all three pollutants. This round value makes the
mass check transparent. Using a field-scale net reduction here could
count bypass twice.

The half, beta and variable cases target the same mean,
since 0.8 × 0.625 = 0.5. For each pollutant, `paired_contact.csv` divides summed exposed
mass by summed design mass across maps. A few maps can yield quite different shares.
A difference between the two random cases also reflects differences in
the positive distributions. Neither case is a forecast of bypass frequency.
These long-term scenarios leave bypassed mass in the residual load. The
model does not reroute water or resolve individual storms.

Each source has unit delivery to its applicable upper and host points.
For delivery from the host catchment to the lower point, assume 0.8
for TN and TP and 0.6 for TSS. Sources entering below the host use
unit delivery. These illustrative ratios make a misplaced or repeated
delivery loss visible. Additional lower inputs cancel in absolute paired
differences only while their delivered contributions stay additive and
unchanged. No whole-basin percentage follows from this exercise.

## Audit the retained results

The collector writes six shared tables per network and a separate
[pool and land-conversion screen](#screen-pool-size-and-signed-removal) for Fivemile. Find the four fixed-contact
checks under `outputs/pools/benchmark/` and all six Fivemile cases under
`outputs/pools/`. Use each exact landscape seed as an integer or text
when joining files.

| File | Check |
|---|---|
| `installation.csv` | Reconcile pool area, contributing area and one-time cost. |
| `sites.csv` | Trace each source to the relevant reporting points. |
| `background_pathways.csv` | Check rate times hectares against kg/yr. One copy is saved after verifying identical masses across cases. |
| `routes.csv` | Inspect each source, host, pathway and pollutant. Eligible mass equals outside-design plus design mass. Design mass equals contacted plus bypassed mass. Residual plus removed equals eligible mass. |
| `contact.csv` | Reconcile design and deep loads at the host. Inspect untreated inputs entering below the host. |
| `outcomes.csv` | Subtract scenario export from baseline export. Verify zero change above the host and apply downstream delivery once. The inventory cost repeats across rows and must be counted once. |

The detailed records remain in each case's `runs/wetland`
folder. The [collector](../../tools/contact.py) rejects a
change in contributors, cost, inventory, paired loads or mass balance
before publishing the paired table.

## Screen pool size and signed removal

The 40% removal test checks the arithmetic. For interpretation, start with
the [cell mass balance](../../empirical/response/cell_audit.md). Across
1,052 days, 20.92% of system TP entered the cell. It retained 6.58% of that
mass, or 1.38% of system inlet TP. The [cell-only
study](../../empirical/cases/cell_mass.yaml) avoids 1.31 kg TP/yr at the
host versus 12.53 in the variable-contact test. Both the contact and
the coefficient changed. The cell ledger gives no credit for detention.
Never add a gross detention difference which includes the cell inflow.

The wetland collector writes `cell_screen.csv` beside the paired table.
It reuses the complete Fivemile maps for a separate arithmetic check.
Keep a single pool size, record year and pollutant when averaging by map.
Each row carries the same one-time gross construction price for its design.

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

Compute the nominal time in days by dividing pool volume in m³ by
208,271 × annual **water** fraction reaching the cell, then multiplying
by 365. This transfers the [monitored annual fractions](../../empirical/response/cell_balance.csv)
to a common flow scale. Ten times the average flow would cut that
time to one tenth. Volume, active storage, overflow and flow timing
require hydraulic design data. No removal curve is fitted to these times.
Hold the **mass** transfer fractions fixed across the two sizes. A larger
pool cannot earn extra mass credit from volume alone.

| Year supplying inlet share and coefficient | TP entering cell / system TP | Cell TP retained | TP avoided with unchanged sources | TP avoided with footprint retirement |
|---|---:|---:|---:|---:|
| 2015 | 21.63% | 1.65% | +0.34 | +2.59 |
| 2016 | 23.88% | −1.26% | −0.29 | +1.98 |

Last two columns are mean kg/yr at the host over the four default maps.
No source conversion gives the first estimate. The second tests full
retirement of production on the 0.8 ha system. Calculate that mass as
0.8 divided by host hectares times the host parcel's own production,
assuming a uniform rate within that parcel and no replacement source.
Subtract it **before** applying annual mass contact and signed retention.
Add the displaced mass once to get total avoided export. This preserves
a cell release even when retirement produces a net improvement. At the
lower point apply the original delivery fraction once. Verify the actual
footprint, crop displacement, new sources and land cost before using
either bound. Site feasibility cannot be inferred from available area.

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
