# Run the East Fork examples

Choose [four short runs](#four-short-runs) to learn the reporting workflow
or [three BMP comparisons](#three-bmp-comparisons) to explore decisions.
You can run any section on its own. If you already have the output for a
study, use its report and skip that command pair.

After [installation](../../readme.md#install), run from the repository root
in Bash or PowerShell. Use a fresh output directory for each study.
Open `report/decision_report.json` under that directory and find the
named entry in `strategies`. The checks below use the bundled seeds and
show rounded results. Total nitrogen (TN) and total phosphorus (TP)
are annual exports in kg/yr. A negative `change` means a reduction.

## Four short runs

The [default list](studies.csv) totals 86 evaluations. These first checks
show how to read summary and detailed reports.

### Watershed

```bash
basin-bmp-run examples/east_fork/watershed/study.yaml outputs/east_fork/watershed
basin-bmp-report outputs/east_fork/watershed
```

In the [36-evaluation preview](watershed/readme.md), read
`metrics.TN_export.1.change.pooled.mean`. The mean nitrogen reduction
rises from **16,323** for `mixed_100` to **49,822** for `mixed_300`.
The preview includes field sources and two illustrative operations.

### Fivemile Creek

```bash
basin-bmp-run examples/east_fork/fivemile/study.yaml outputs/east_fork/fivemile
basin-bmp-report outputs/east_fork/fivemile
```

The [48-evaluation comparison](fivemile/readme.md) retains detailed records.
Read `metrics.TP_export.1.change.mean`. Under the same $87,990 payment cap,
mean TP avoided is **351.99** for no-till, **123.04** for cover crops and
**384.21** for nutrient management. Compare actual spending and field counts
under `evaluated_implementation`.

### Livestock

```bash
basin-bmp-run examples/east_fork/livestock/study_stat.yaml outputs/east_fork/livestock_background
basin-bmp-report --diagnostics outputs/east_fork/livestock_background
basin-bmp-run examples/east_fork/livestock/study_stat_animals.yaml outputs/east_fork/livestock_animals
basin-bmp-report --diagnostics outputs/east_fork/livestock_animals
```

For these [two untreated runs](livestock/readme.md), subtract the background
`metrics.TN_export.1.baseline.mean` from the value with animals. The net
increase is **281.46** for TN and **72.20** for TP. Both runs have zero
`change.mean` because neither installs BMPs.

## Three BMP comparisons

These three [catalog entries](research/studies.csv) total 140 evaluations.
Each asks a different question. Keep the source areas and costs separate.
The small numbers of plans and draws make the results illustrative.

### Which field plans meet both targets within budget?

```bash
basin-bmp-run examples/east_fork/watershed/study_combined.yaml outputs/east_fork/watershed_combined
basin-bmp-report outputs/east_fork/watershed_combined
```

The [combined uncertainty study](watershed/uncertainty.md) crosses nine
plans with two load maps, two response profiles and two repeats for 72 evaluations.
It covers field sources on 38.03% of the watershed and excludes livestock.
The $600,000 budget checks the cost of each complete plan after placement.

For `mixed_300`, compare `decisions.all_targets` with
`decisions.joint_budget_all_targets`. **19 of 24** evaluations meet the
reduction targets of 42,000 kg TN and 2,500 kg TP per year. **None** also
meets the budget. Only three distinct plans underlie those 24 evaluations.

In the TN change variance breakdown for this strategy, response profiles
account for about 57% and load maps for 36%. Each group combines several
processes. The [uncertainty guide](watershed/uncertainty.md) explains the
remaining components and how to retest the same plans at $700,000.

### Where does a cover crop budget help most?

```bash
basin-bmp-run examples/east_fork/monitoring/study.yaml outputs/east_fork/monitoring
basin-bmp-report outputs/east_fork/monitoring
```

The [Fivemile study](monitoring/readme.md) includes the original 48 crop
evaluations and 16 with restricted offers. The $87,990 cap limits enrollment.
Compare `uniform_budget_340` with `lower_only_340`. Negate `change.mean`
under each `TP_export` location to read mean TP avoided.

| Reporting area | Unrestricted | Restricted |
|---|---:|---:|
| `lower` · 75 crop units | 24.70 | 96.92 |
| `all_crops` · 309 crop units | 123.04 | 96.92 |

Targeting improves the local mean while reducing the total. The 75 units
are part of the 309. Their boundary is provisional. The measured stream
concentrations in mg/L cannot verify these annual reductions.

### What does treatment at each livestock source accomplish?

```bash
basin-bmp-run examples/east_fork/livestock/study_treatment.yaml outputs/east_fork/livestock_treatment
basin-bmp-report --diagnostics outputs/east_fork/livestock_treatment
```

The [four programs](livestock/treatment.md) isolate manure from two synthetic
operations. Read `metrics.TN_export.1.scenario.mean`. TN remaining falls
from **283.96** untreated to **121.34** with waste storage and **111.21**
with both storage and receiving-field nutrient management. Field treatment
alone leaves **273.83**. Facility costs are unknown.

The untreated value exceeds the introductory increase by **2.50** kg TN/yr.
The introductory pair accounts for field background displaced by the lots.
This study starts with zero field background. Check direct runoff and field
export in `afo_operation_budgets` via `report/diagnostics/index.json`.

## Check the outputs

Keep each output directory together. Confirm `status` is `complete` in
`study_manifest.json` and `report/report_manifest.json`. For plots, see
`report/figures/plot_index.json`. The two catalogs give the expected
evaluation counts and SHA-256 digests of the study and evaluation YAML
with LF line endings. The [research guide](research/readme.md) links to
additional sensitivity tests, including incomplete livestock inventories.
For the [20 empirical cases](empirical/readme.md), use the separate
[case catalog](empirical/cases.csv) with report flags and model digests.
