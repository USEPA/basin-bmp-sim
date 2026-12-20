# How much can field placement and BMP performance change East Fork exports?

For the full [watershed uncertainty experiment](uncertainty.md), start
with the 72-evaluation combined study. It varies field plans, spatially
shared loads, nutrient pathways, treatment exposure, performance and
failure. The companion studies examine adoption, prices and delivery.

Run this [36-evaluation preview](study.yaml) from the repository root after
installation. Choose a fresh output directory.

```bash
basin-bmp-run examples/east_fork/watershed/study.yaml outputs/east_fork/watershed
basin-bmp-report outputs/east_fork/watershed
```

Compare `mixed_100` with `mixed_300` to change the placement limit.
Compare `mixed_300` with `cover_300` to replace the mix of no-till, cover
crops and nutrient management with cover crops alone. The $600,000
analysis budget checks affordability after placement.

The [evaluation](evaluation.yaml) holds each of the three inventories per
strategy fixed across two shared draws of the BMP failure probability.
Each combination gets two replicates. Individual failures, parcel loads
and practice efficiencies can vary between replicates. The [statistical
formulation](../statistical/stochastic/formulation.yaml) fixes the
[background pathway shares](../statistical/pathways.md).

## Read the report

Under `outputs/east_fork/watershed/report`, open `decision_report.json`.
For each strategy, follow `metrics` → `TN_export` → `1` → `change` → `pooled` → `mean`.
Negative change means less nitrogen exported in kg/yr. Under
`change` → `variance`, compare the
[variance components](../../../docs/uncertainty_analysis.md#summaries-and-finite-grid-variance-partition)
across inventories, parameter sets and replicates. The within-combination
component mixes several sources of variation.

Use `figures/plot_index.json` to find the nitrogen variance plots for
`quantity: change` and the budget plot for the 42,000 kg/yr reduction
target. The numerical report also includes phosphorus and suspended
solids. To render other [plot types](../../../docs/ensemble_analysis.md)
in a fresh run, edit the study's `plots` settings.

Outlet 1 sums background export from 2,563 parcels covering 38.03% of
the watershed. The strategies place field BMPs. The [livestock studies](../livestock/readme.md)
use a separate source budget.
This small sample demonstrates the method. A reliable ranking requires
more draws.

## Original studies

- Statistical formulation · [fixed inputs](../statistical/deterministic/study.yaml) and [3,000-evaluation stochastic study](../statistical/stochastic/study.yaml)
- PLET/RUSLE · [fixed inputs](../plet_rusle/deterministic/study.yaml) and [stochastic inputs](../plet_rusle/stochastic/study.yaml)

See [TMDL boundaries](../empirical/boundaries/readme.md) and [the contributing area](../empirical/boundaries/geography.md) before comparing modeled mass with published allocations.
