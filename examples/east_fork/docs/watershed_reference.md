# East Fork watershed reference

These four controls treat and price entire crop-dominant parcels.
Use [cultivated EF-3](../watershed/uncertainty.md) to assess plans
on mapped cropland or the [preview](../watershed/readme.md) to check
summary reports.

## Four original controls

The deterministic statistical study checks installation. Its stochastic
counterpart tests how placement and response affect cost and nitrogen
reduction. Two PLET/RUSLE studies model runoff and erosion on the same
2,563 parcels (38.03% of East Fork). All targets apply to this area.
See the [source balance](../delivery.md), [verification](../research/verification.md)
and [input evidence](../evidence/readme.md) before interpreting differences.

PLET/RUSLE excludes practice code 412. The [35 ft buffer efficiencies](../plet_rusle/reference/grass_buffer_efficiencies.csv)
describe overland flow, while the costs describe waterway construction.
Match design, eligibility, price and removal to the
[practice being modeled](../../../docs/bundled_models/bmp_simulation.md#grassed-waterways-and-filter-strips).

## Uncertainty-informed water-quality planning tutorial

From the repository root, install with `python -m pip install -e .`.
Run this six-evaluation check in a fresh directory.

```bash
basin-bmp-run examples/east_fork/statistical/deterministic/study.yaml outputs/east_fork_smoke_study
basin-bmp-report outputs/east_fork_smoke_study
```

Compare 20 and 10 cover crop placements with fixed scientific inputs.
Each strategy allows 12 plans. `evaluation.yaml` selects IDs 1–3 for
annual total nitrogen (TN), total phosphorus (TP) and total suspended
solids (TSS) export at outlet 1. Placement varies across plans.

In `outputs/east_fork_smoke_study/report/decision_report.json`, compare
`decisions.targets` and `decisions.joint_budget_targets`. **All six plans
reduce TN by at least 100 kg/yr. None fits $20,000.** Even the cheapest
10-placement plan costs $41,604.85 at FY 2025 gross prices.

`report/figures/plot_index.json` lists figures and reasons for skipped
plots. The `budget` plot tests the affordable portion of each plan in
placement order.

## Choose a study

All four use `execution.retention: summary`. Multiply strategies ×
inventories per strategy × parameter sets × repeats for total evaluations.

| Study configuration | Strategies and maximum placements per inventory | Inventories per strategy | Parameter sets × replicates | Total evaluations | Scientific configuration |
|---|---|---:|---:|---:|---|
| [Statistical, deterministic](../statistical/deterministic/study.yaml) | Cover crops, 20 or 10 | 3 of 12 | 1 × 1 | 6 | [Formulation](../statistical/deterministic/formulation.yaml) |
| [Statistical, stochastic](../statistical/stochastic/study.yaml) | Mixed practices, 100 or 300, and cover crops, 300 | 100 | 5 × 2 | 3,000 | [Formulation](../statistical/stochastic/formulation.yaml) |
| [PLET/RUSLE, deterministic](../plet_rusle/deterministic/study.yaml) | Cover crops, 20 | 3 | 1 × 1 | 3 | [Formulation](../plet_rusle/deterministic/formulation.yaml) |
| [PLET/RUSLE, stochastic](../plet_rusle/stochastic/study.yaml) | Cover crops, 20 | 3 | 2 × 2 | 12 | [Formulation](../plet_rusle/stochastic/formulation.yaml) |

For PLET/RUSLE, pass the selected `study.yaml` path and a new output
folder to `basin-bmp-run`, then the folder to `basin-bmp-report`.

### Choose saved detail before a larger run

Select `execution.retention` before running a copy of the study.
Saving more detail later requires rerunning it.

| Planned use | Retention | What is saved |
|---|---|---|
| Report the configured decisions | `summary` | Aggregates and configured samples or trajectories |
| Test new targets, budgets or cost per kilogram | `compact` | Complete scalar response grid by default |
| Reuse a plan or inspect its evaluation | `detailed` | Responses and evaluated inventories |

For an initial report from individual records set `analysis.analysis_mode`
to `records`. For later reports set `analysis_mode: records` in a separate
analysis file. [Scientific tables](#inspect-scientific-tables-and-actual-ordered-effects)
also need `diagnostics: true` in the evaluation. See the [retention guide](../../../docs/study_execution.md#source-execution-and-retention)
for filtering and history options.

## Stochastic water-quality planning demonstration

Compare 100 and 300 mixed placements, then compare 300 mixed placements
with 300 cover crops. Mixed plans give equal weights to cover crops (340),
no-till (329) and nutrient management (590). All three programs draw
from 2,433 eligible sites and charge the gross rates in `bmp_cost.csv`.

```bash
basin-bmp-run examples/east_fork/statistical/stochastic/study.yaml outputs/east_fork_study
basin-bmp-report outputs/east_fork_study
```

Each program evaluates 100 plans under five failure probabilities with
two repeats each. The 42,000 kg/yr TN target and $600,000 budget apply
after placement. For a smaller run, the [preview](../watershed/study.yaml)
uses three plans, two probabilities and two repeats per program.

Open `outputs/east_fork_study/report/figures/plot_index.json`.

- `envelope` shows how reductions vary with spending or placement count.
- `heatmap` shows the share meeting each percentage reduction from its
  paired baseline across budgets.
- `budget` tests the TN target using the longest affordable initial
  sequence of placements. It does not optimize the order. Check counts
  against `report/decision_report.json`.

### Retain and reuse inventories for formulation comparisons

The study directory stores the resolved plan, completion metadata and
one folder per strategy in `runs/`. Resume with `--resume`. Regenerate the
original report with `basin-bmp-report STUDY_DIR --output-dir NEW_REPORT_DIR`.

**Change the model.** Run a copy with `execution.retention` set to `detailed`.
In a second study, choose a [compatible evaluation](../../../docs/bundled_models/annual_execution.md#compatible-physical-and-scientific-inputs).
Point each `inventory_source` to its saved run directory, such as
`outputs/retained_study/runs/up_to_20_placements`, relative to the second
study file. This [reuses placements, designs, costs and IDs](../../../docs/study_execution.md#reuse-identical-inventories).

**Change a threshold.** [Analyze retained records](../../../docs/ensemble_analysis.md#analyze-completed-runs)
for new budgets, scalar targets, cost effectiveness or exact distributions
without new evaluations. A `trajectory` block can change budgets, placement
grids and history. Rebuilding curves requires full inventories plus BMP
contributions or modeled sequence states.

### Inspect scientific tables and actual ordered effects

For a diagnostic run, copy the entire
`examples/east_fork/statistical/deterministic` directory to `local_studies/east_fork_diagnostics`. In its
`evaluation.yaml`, add `diagnostics: true`. In its `study.yaml`, set
`execution.retention: detailed` and `analysis.analysis_mode: records`. Keep the
existing settings and scientific inputs. Optionally add `history: all` inside
the evaluation's existing `trajectory` block to retain all six ordered paths.

```bash
basin-bmp-run local_studies/east_fork_diagnostics/study.yaml outputs/east_fork_diagnostics
basin-bmp-report outputs/east_fork_diagnostics --diagnostics
```

`report/diagnostics/index.json` lists CSVs of parcel loads and BMP effects
by plan, parameter set and repeat. Retained outlet values track each
placement in the original order. Reordering or selecting arbitrary subsets
requires reevaluation. See [diagnostic options](../../../docs/bundled_models/annual_execution.md#scientific-diagnostics)
for reference values and storage needs before saving parcel data for
3,000 evaluations.

## Inputs and model options

Copy the entire study folder, including GeoPackages, CSVs and references.

| File | What to change |
|---|---|
| `study.yaml` | Strategies, execution, retention and analysis |
| `evaluation.yaml` | Sampling design, metrics and targets |
| `formulation.yaml` | Scientific settings and input data |

The deterministic statistical study links to `strategies/` for design,
selection and costs. Others define strategies inline and share physical
inputs through `strategy_defaults`. See the [configuration guide](../../../docs/bundled_models/input_output_reference.md)
and [GIS workflow](../../../docs/standalone_generation.md).

All four controls omit explicit [livestock sources](../livestock/readme.md).
Before adding [animal operations](../../../docs/bundled_models/animal_feeding_operations.md),
check hosts, receiving land, displaced area and manure already in background
rates. See the [facility guide](../../../docs/bundled_models/annual_execution.md#animal-feeding-operations-and-features).

Run `python -m pytest examples/east_fork/tests` for example checks and
`python -m pytest scripts` for integration and documentation tests.

## Interpret the example results

**Spatial scope.** The 2,563 sources span 49,230.36 of 129,457.25 ha
after clipping, with no overlapping area. Avoid extrapolating to the
missing land without matched observations. Only 2,433 sites are
[eligible](../eligibility.md). Two excluded cropland parcels and all
76 pasture, 28 forest and 24 urban parcels still supply loads. Whole-parcel
pricing can overstate crop acreage. Regenerate plans if eligibility changes.

**Statistical inputs.** Each parcel has one rate per pollutant.
[Pathways](../statistical/pathways.md) split TN and TP into 30% surface,
40% shallow and 30% deep flow. TSS stays on the surface. The following
rates come from `input_pollutant_load_rate` in the two statistical
`parcels.gpkg` files.

| Pollutant | Fixed rate / stochastic median (kg/ha/yr) | Stochastic mean (kg/ha/yr) |
|---|---:|---:|
| TN | 25 | 34.5 |
| TP | 1.3 | 2.8325 |
| TSS | 250 | 508.75 |

The area under each piecewise linear quantile curve gives its mean.
Skewed rates raise expected loading in the stochastic study, so the
difference between studies combines a shift in mean and a change in spread.

**Costs.** All four controls use [FY 2025 Ohio gross prices](../practices/costs.md).
Fivemile uses public payments for enrollment.

**PLET/RUSLE.** Both [HUC packages](../plet_rusle/rebuild.md) use Table 7
for nonurban surface nutrients, Table 7a for groundwater and nine urban
categories on 24 parcels. Rainfall corrections remain ambiguous for
two HUCs (513 parcels). All controls assume every unit of export reaches
the outlet. The [sediment comparison](../delivery.md) varies delivery of
soil loss and associated nutrients. Neither assumption establishes
observed export.

PLET fixes cover crop removal at 20% of surface TN, 7% of surface TP and
10% of TSS. Even in the stochastic input, `Min`, `Mean` and `Max` coincide.
Baseline loads, failures and placement still vary. `mixed` flags unresolved
sources of variability. Failed practices retain 25% of sampled efficiency
in the stochastic statistical study and 50% in stochastic PLET
(`bmp_fail_reduction`).

**Targets.** `change` equals scenario minus baseline. The stochastic
statistical study requires TN change ≤ −42,000 kg/yr. The others require
≤ −100 kg/yr. `evaluation.yaml` defines the decision. The `outlet_stats`
mean/target references (489,542/271,764 for TN and 79,303/55,076 kg/yr
for TP) serve only as context.

**Sample size.** The 1,000 evaluations per stochastic statistical program
share 100 plans and five parameter sets. Assuming independent trials can
understate [sampling uncertainty](../../../docs/uncertainty_analysis.md#summaries-and-finite-grid-variance-partition).
