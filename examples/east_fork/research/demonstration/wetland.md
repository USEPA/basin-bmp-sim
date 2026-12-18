# Which sources reach a constructed wetland?

A wetland can intercept load from other parcels, including a field two
links upstream. This experiment asks how the same installation changes
annual export when some of that load bypasses it. It uses the framework's
inventory generator and statistical annual evaluator. The calculations
below provide independent checks on retained results.

## Run the example

Use the [published studies](../../science/wetland/readme.md) directly.
For example, run the variable-contact case from the repository root.

```bash
basin-bmp-run examples/east_fork/science/wetland/fivemile/study_variable.yaml outputs/wetland_variable
basin-bmp-report outputs/wetland_variable --diagnostics
```

For the full set of mass ledgers or a different seed, prepare all ten
studies in a fresh directory.

```bash
python -m examples.east_fork.tools.cases wetland outputs/pools --landscapes 4 --seed 901
```

Run each row of `outputs/pools/studies.csv` using the [batch instructions](../workflows.md).
Keep the inputs together. Then check the paired results.

```bash
python -m examples.east_fork.tools.cases wetland outputs/pools --collect
```

Inspect `paired_contact.csv` for the six contact assumptions. Increase
`--landscapes` during preparation for more paired draws and use `--seed`
for an independent repeat. The physical inventory stays fixed.
The custom `wetland.pdf` and `index.html` belong to archived demonstrations.

## First check four hectares by hand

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

## Then trace seven whole parcels in Fivemile

The [network check](../../tools/contact.py)
traces every contributor to parcel 1374 through the full statistical
[control](../../statistical/deterministic/parcels.gpkg) before screening the
result. It verifies the six internal links and the original outgoing
link to 1389. Only that last link is cut. All seven parcels lie within
Fivemile Creek (HUC12 050902021102) according to the control, pass its
crop eligibility screen and have no assigned animal operation or manure
field. Their original polygons are retained. These are modeled links and
accounting points. Field drainage and wetland suitability remain unverified.

| Reporting parcel | Included sources | Area (ha) |
|---|---|---:|
| Upper 1341 | 1322 and 1341 | 26.26 |
| Host 1365 | Upper branch plus 1348 and 1365 | 45.85 |
| Lower 1374 | Host catchment plus 1358, 1367 and 1374 | 106.11 |

The points overlap. Never add their totals. The topology allows a
two-link source, a second branch at the host and untreated tributaries
below it. The crop-only pilot has no such links. This example applies the
pilot's mean-matched load curves to **whole parcel areas**, including
the wetland footprint. It makes no land-conversion adjustment. The four
original East Fork studies and the pilot's practice rankings are unchanged.

Only the designated host is eligible for CPS 656. The standard deterministic
design covers the host alone. Instead, one physical draw with strategy
seed 1 gives a 2.399 ha wetland within the 10.044 ha host. We check
that the area times one plus the saved catchment ratio covers all
45.85 ha and that each contributing parcel has a design fraction of one.
This checks area coverage only. Hydraulic capacity requires site data.
For pricing, treat the modeled footprint as the pool. The [FY 2025
light planting scenario](../../practices/structural_costs.md) assigns
$11,715.99 per pool acre, or $69,453.51 once for the connected wetland.
The estimate excludes other works, operation, maintenance and land.
Use `--scenario 12` for earthwork alone or `--scenario 1` for dense
planting. Use `--legacy-costs` to reproduce the earlier $52,778.33.
Use the same pricing flag during preparation and collection. All three
options retain the same four contributing parcels.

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

| Study suffix | Contact fraction on each eligible route |
|---|---|
| `none` | Zero |
| `half` | 0.5 |
| `beta` | Positive beta draw with mean 0.5 and concentration 12 |
| `variable` | Zero with probability 0.2, otherwise a beta draw with mean 0.625 and concentration 12 |
| `disconnected` | Zero on both paths from 1322, full elsewhere. The benchmark uses 101. |
| `full` | One |

The half, beta and variable cases target the same mean,
since 0.8 × 0.625 = 0.5. The paired table divides summed exposed TN by
summed eligible TN across maps. A few maps can yield quite different shares.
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

Each network has five mass and site tables plus `installation.csv` for the booked pool. Find the four fixed-contact checks
under `benchmark/`. The Fivemile example adds both random contact cases.
Use the exact landscape seed as an integer or text when joining files.

| File | Check |
|---|---|
| `sites.csv` | Trace each source to the relevant reporting points. |
| `background_pathways.csv` | Check rate times hectares against kg/yr. One copy is saved after verifying identical masses across cases. |
| `routes.csv` | Inspect each source, host, pathway and pollutant. Eligible mass equals outside-design plus design mass. Design mass equals contacted plus bypassed mass. Residual plus removed equals eligible mass. |
| `contact.csv` | Reconcile design and deep loads at the host. Inspect untreated inputs entering below the host. |
| `outcomes.csv` | Subtract scenario export from baseline export. Verify zero change above the host and apply downstream delivery once. The inventory cost repeats across rows and must be counted once. |

The original detailed records remain in each case's `runs/wetland`
folder. The [collector](../../tools/contact.py) rejects a
change in contributors, cost, inventory, paired loads or mass balance
before publishing the paired table.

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
