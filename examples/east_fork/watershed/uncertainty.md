# What makes an East Fork BMP plan meet its targets?

Start with EF-3. It crosses nine field plans with two possible load maps,
two BMP response profiles and two conditional repeats. The other experiments
isolate parts of that comparison. Use the installed framework from the
repository root and a fresh output directory for each study.

| Experiment | What changes | What stays fixed | Annual evaluations |
|---|---|---|---:|
| [EF-1](study_implementation.yaml) | Placements, previous use, participation and prices | Scientific inputs | 18 |
| [EF-2](study_science.yaml) | Loads, pathways, susceptibility, performance and failure | One mixed plan | 8 |
| [EF-3](study_combined.yaml) | Plans and scientific inputs together | Eligibility rules and unit prices | 72 |
| EF-4 | [Statistical](../science/balance/study.yaml), [PLET/RUSLE](study_plet.yaml) and [erosion delivery](study_delivery.yaml) | One cover crop plan | 3 |

The [input guide](../data/watershed/readme.md) documents the assumptions.
All cases use background loads from 2,563 parcels covering 38.03% of
the watershed. EF-1 to EF-3 use unit delivery. EF-4 also tests sediment
delivery within PLET/RUSLE. None adds explicit livestock loads. See the
[livestock studies](../livestock/readme.md) for a separate comparison.
The [short preview](readme.md) provides 36 evaluations.

## EF-3 · Compare strategies and explain variation

```bash
basin-bmp-run examples/east_fork/watershed/study_combined.yaml outputs/east_fork/watershed_combined
basin-bmp-report outputs/east_fork/watershed_combined
```

Each strategy generates three plans. Compare `mixed_100` and `mixed_300`
to raise the placement limit, then compare `mixed_300` and `cover_300` to
change the available practices at the same limit. Each full plan faces
two illustrative annual reduction targets at outlet 1, 42,000 kg total
nitrogen (TN) and 2,500 kg total phosphorus (TP). The $600,000 budget
tests the cost of the whole plan after placement.

Open `report/decision_report.json` in the study output directory.
The distributed inputs and seeds give these checks, rounded for display.

| Strategy | Mean gross cost | Mean TN avoided (kg/yr) | Mean TP avoided (kg/yr) | Both targets | Both within budget |
|---|---:|---:|---:|---:|---:|
| `mixed_100` | $210,634 | 16,196 | 1,246 | 0/24 | 0/24 |
| `mixed_300` | $689,074 | 50,413 | 3,747 | 19/24 | 0/24 |
| `cover_300` | $1,201,226 | 72,483 | 4,070 | 24/24 | 0/24 |

Under each strategy, use the following report entries.

- `metrics` → `TN_export` → `1` → `change` gives the distribution of
  scenario minus baseline. Negate the mean for avoided mass. To report an
  avoided-mass interval, negate and reverse the endpoints. The same rules
  apply to `TP_export` and `TSS_export`.
- `uncertainty_metrics` → `TN_export` → `1` → `change` →
  `crossed_factor_variance` gives the [eight variance components](../../../docs/crossed_factor_analysis.md).
  For `mixed_300`, the response profile accounts for about 57% and the map
  for 36% of this grid's TN change variance. Map effects include loads,
  pathways and susceptibility. Response effects combine efficiencies and
  failure probability. The partition cannot separate processes within
  those groups.
- `decisions` → `all_targets` counts both targets in the same evaluation.
  `joint_budget_all_targets` also requires the plan to be affordable.
  `cost_effectiveness` reports cost per kg of positive TN benefit. Check
  the count of nonpositive outcomes before comparing ratios.
- `report/figures/plot_index.json` lists distribution, variance and
  budget figures. The TN budget curve uses the affordable prefix in
  placement order. A partial plan can fit even when the full plan exceeds
  the budget.

Only three plans enter each strategy's 24 evaluations. Treat the counts
and variance shares as teaching results. For a decision study, increase
the number of plans, maps and responses and check [independent replications](../../../docs/independent_replications.md).

### Change the budget using the same outcomes

The [alternate analysis](analysis_700k.yaml) tests a $700,000 cap without
regenerating plans. It expects the completed EF-3 directory shown above.
If you chose a different destination, update the three `results_dir` paths
relative to the analysis YAML.

```bash
basin-bmp-analyze examples/east_fork/watershed/analysis_700k.yaml outputs/east_fork/watershed_700k/decision_report.json
```

Two of the three `mixed_300` plans now fit. They account for 16 evaluations.
Of those, 12 meet both targets. All 24 scientific responses stay the same.

## EF-1 · Change implementation

```bash
basin-bmp-run examples/east_fork/watershed/study_implementation.yaml outputs/east_fork/watershed_implementation
basin-bmp-report outputs/east_fork/watershed_implementation
```

The first three strategies use the same nine inventories as EF-3. For the
additional cases, compare `mixed_300` → `after_prior` → `participants` to
exclude prior users and then restrict the willing hosts. Each restriction
changes the drawing pool. Compare `mixed_300` with `price_up` for a 10%
gross price increase on the same placements. Mean gross cost rises from
$689,074 to $757,981 with identical pollutant outcomes.

The [fixed scientific inputs](../statistical/deterministic/formulation.yaml)
use median field rates and fixed efficiencies. The variable curves have
different means. Subtracting EF-1 means or variances from EF-3 cannot
isolate scientific uncertainty. Use the crossed partition in EF-3.

## EF-2 · Change science on one plan

```bash
basin-bmp-run examples/east_fork/watershed/study_science.yaml outputs/east_fork/watershed_science
basin-bmp-report outputs/east_fork/watershed_science
```

This reproduces the first `mixed_300` inventory and its eight EF-3
responses. Skip the additional run if you only need the combined results.
Look for the TN trajectory figures to see how benefit varies along the
same placement order. The plan costs $662,959.62 in every evaluation.

## EF-4 · Hold the cover crop plan fixed

```bash
basin-bmp-run examples/east_fork/science/balance/study.yaml outputs/east_fork/science_balance_study
basin-bmp-report --diagnostics outputs/east_fork/science_balance_study
basin-bmp-run examples/east_fork/watershed/study_plet.yaml outputs/east_fork/watershed_plet
basin-bmp-report --diagnostics outputs/east_fork/watershed_plet
basin-bmp-run examples/east_fork/watershed/study_delivery.yaml outputs/east_fork/watershed_delivery
basin-bmp-report --diagnostics outputs/east_fork/watershed_delivery
```

Each study generates inventory 1 from the same [20-placement strategy](../statistical/deterministic/strategies/cover_20.yaml).
Reuse the statistical control if already completed. The inventory costs
$81,460.17 in every case. Compare the two unit-delivery cases first. Their
difference includes model-specific inputs and equations. Then compare
the two PLET/RUSLE cases. Only the latter pair isolates the internal
erosion delivery assumption. TSS avoided falls from 291,387 to 39,305
kg/yr. Use `report/diagnostics/index.json` and the [independent balance](../delivery.md#deterministic-checks)
to trace the difference. These alternatives carry no assigned probabilities.
