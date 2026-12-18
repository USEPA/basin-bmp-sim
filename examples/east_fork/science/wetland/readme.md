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
The model removes 40% of contacted mass. Deep subsurface loads bypass treatment.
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
minus baseline, so a negative change means less export. The upper, host and
lower points overlap. Compare their changes separately. The diagnostic index
at `report/diagnostics/index.json` identifies the source masses in
`background_pathways` and the contact and bypass records in `bmp_exposure`.
The study retains detailed records in `runs/wetland/stream.sqlite`.

The benchmark routes four one-hectare parcels from 101 to 104 in order.
The wetland on 103 leaves the upper point at 102 unchanged. Full contact
removes 21 kg of nitrogen per year at the host. Downstream delivery is 0.8
for nutrients and 0.6 for suspended solids. The fourth parcel adds unchanged
loads below the wetland.

| Annual export at 104 (kg/yr) | TN | TP | TSS |
|---|---:|---:|---:|
| Baseline | 85 | 4.42 | 700 |
| Full contact | 68.2 | 3.5464 | 520 |
| Source 101 disconnected | 73.8 | 3.8376 | 580 |

Fivemile uses the seven whole parcels and four paired landscape seeds from
the East Fork connected wetland experiment. Parcels 1322 and 1341 drain past
the upper point at 1341. They join 1348 and 1365 at the wetland on 1365.
Parcels 1358, 1367 and 1374 contribute below it. At 1374, the first landscape
shows 93.398 kg/yr less nitrogen under variable contact. The four landscapes
illustrate model behavior. Local drainage, site suitability and contact
probabilities remain unverified.

The GeoPackages and contact inputs come from the archived East Fork 04
review. Fivemile uses its stochastic parcel file for both the physical
strategy and annual evaluation. These studies use the [FY 2025 gross
light planting rate](../../practices/cost_inputs.csv) for CPS 656 scenario 2,
$11,715.99 per pool acre. The 2.399 ha Fivemile pool costs $69,453.51 once.
The four contributing parcels cover 45.85 ha. The gross estimate excludes
land, maintenance and additional structures.

To rebuild the two networks, follow the [wetland workflow](../../research/workflows.md).
The collector checks route contributions at all three outlets and records
the disconnected branch separately. Check the candidate flow paths again
if the geography changes.
