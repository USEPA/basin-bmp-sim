# How much can field placement and BMP performance change East Fork exports?

Start with [cultivated EF-3](uncertainty.md) for a $600,000 plan.
Two of the three mixed plans with 300 placements fit the budget. None
of their 24 outcomes reached both nutrient targets. The guide tests
how loading rates and treatment of deep losses change those results.

## Summary retention check

The [36-evaluation preview](study.yaml) checks reporting with limited
saved detail. It treats and prices whole crop-dominant parcels and
tests **nitrogen only**. Run from the repository root in a fresh directory.

```bash
basin-bmp-run examples/east_fork/watershed/study.yaml outputs/east_fork/watershed
basin-bmp-report outputs/east_fork/watershed
```

Compare `mixed_100` with `mixed_300` to raise the placement cap. Compare
`mixed_300` with `cover_300` to replace no-till, nutrient management and
cover crops with cover crops alone. The $600,000 cap tests completed plans.

The [evaluation](evaluation.yaml) crosses three plans per strategy with
two failure probabilities and two repeats per combination. Failures, parcel loads
and efficiencies vary across repeats. The [statistical model](../statistical/stochastic/formulation.yaml)
holds [pathway shares](../statistical/pathways.md) fixed.

### Read the preview report

In `outputs/east_fork/watershed/report`, open `decision_report.json`.
For each strategy, a negative `metrics → TN_export → 1 → change → pooled → mean`
means less nitrogen exported (kg/yr). Under `change → variance`, compare
[variation across plans, probabilities and repeats](../../../docs/uncertainty_analysis.md#summaries-and-finite-grid-variance-partition).
Several inputs vary within each repeat, so this small sample cannot
isolate individual effects or establish a reliable ranking.

`figures/plot_index.json` lists nitrogen variance plots and budget plots
for the 42,000 kg/yr reduction target. The report includes phosphorus
and suspended solids. Change `plots` before a fresh run for
[other figures](../../../docs/ensemble_analysis.md).

Outlet 1 sums background exports from 2,563 parcels (38.03% of East Fork).
[Livestock](../livestock/readme.md) has a separate source budget.

## Original studies

- Statistical formulation · [fixed inputs](../statistical/deterministic/study.yaml) and [3,000-evaluation stochastic study](../statistical/stochastic/study.yaml)
- PLET/RUSLE · [fixed inputs](../plet_rusle/deterministic/study.yaml) and [stochastic inputs](../plet_rusle/stochastic/study.yaml)

See [TMDL boundaries](../empirical/boundaries/readme.md) and [the contributing area](../empirical/boundaries/geography.md) before comparing modeled mass with published allocations.
