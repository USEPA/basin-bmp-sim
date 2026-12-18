# Where do livestock BMPs reduce nutrient losses?

The same nitrogen and phosphorus can leave a facility in runoff or travel
to a field in collected manure. A practice that increases collection can
therefore shift some of the loss to fields. These three studies use the
packaged annual model to track both routes.

All operations are synthetic. The [input guide](../data/livestock/readme.md)
describes the animal and field assumptions. Each study runs independently
from the repository root after installation. Choose fresh output directories.

## AFO-1 to AFO-4 · Compare four programs

```bash
basin-bmp-run examples/east_fork/livestock/study_treatment.yaml outputs/east_fork/livestock_treatment
basin-bmp-report --diagnostics outputs/east_fork/livestock_treatment
```

The [four evaluations](study_treatment.yaml) use the same two operations.
Waste storage (CPS 313) treats direct facility runoff. Nutrient management
(CPS 590) acts on the three receiving fields. We set all other background
loads to zero so only manure-derived loads receive field treatment credit.

In `report/decision_report.json`, find each program under `strategies`.
Read `metrics` → `TN_export` or `TP_export` → `1` → `scenario` → `mean`.
Avoided mass equals baseline minus scenario, the negative of `change.mean`.
All quantities below are kg/yr under unit delivery.

| Program | TN remaining | TP remaining | TN avoided | TP avoided |
|---|---:|---:|---:|---:|
| AFO-1 · `untreated` | 283.96 | 72.33 | 0.00 | 0.00 |
| AFO-2 · `facilities` | 121.34 | 31.71 | 162.62 | 40.62 |
| AFO-3 · `fields` | 273.83 | 70.48 | 10.13 | 1.85 |
| AFO-4 · `combined` | 111.21 | 29.86 | 172.75 | 42.47 |

**Why is AFO-1 higher than the [introductory comparison](readme.md)?**
The introductory pair measures the net effect of adding two lots to the
watershed. Their 0.10 ha displaces 2.50 kg TN and 0.13 kg TP of background
per year. Here we count only direct release and field export. Keep these
results separate from watershed and Fivemile totals.

## What if storage also increases collection?

```bash
basin-bmp-run examples/east_fork/livestock/study_recovery.yaml outputs/east_fork/livestock_recovery
basin-bmp-report --diagnostics outputs/east_fork/livestock_recovery
```

The [recovery study](study_recovery.yaml) reuses all four plans. Each
installed facility now recovers half the previously uncollected manure,
raising collection from 80% to 90%. The same fields receive more manure.

For `facilities`, direct TN runoff falls from 87.56 to 43.78 kg/yr while
field export rises from 33.78 to 38.00 kg/yr. The net additional reduction
is 39.56 kg TN/yr. With recovery, `combined` avoids **213.58 kg TN and
55.66 kg TP per year**. Adding separate practice benefits would miss the
effect of field treatment on the extra manure.

## AFO-5 · What if the program misses an operation?

This comparison varies which sites receive treatment. To see what
happens when a herd is missing from the source inventory itself, use
the [separate inventory comparison](inventory.md).

```bash
basin-bmp-run examples/east_fork/livestock/study_coverage.yaml outputs/east_fork/livestock_coverage
basin-bmp-report --diagnostics outputs/east_fork/livestock_coverage
```

The [coverage study](study_coverage.yaml) includes an additional synthetic
operation in **every** load calculation. The original four programs still
have access only to the initial two facilities and three candidate fields.
Two additional programs expand coverage. Compare programs within this study
so the underlying animals, management draws and receiver assignments match.

| Coverage | Mean TN avoided (kg/yr) | Mean TP avoided (kg/yr) |
|---|---:|---:|
| `combined` · original sites | 188.46 | 43.08 |
| `combined_three_lots` · add the third facility | 236.23 | 55.09 |
| `all_sites` · also treat its receiving field | 239.57 | 55.62 |

The last field may receive manure from two operations. Its benefit includes
both sources whenever they share it. Four parameter sets with four repeats
give 16 evaluations per program. The means illustrate sensitivity to
incomplete coverage. They cannot estimate the number or impact of missing
operations in East Fork. Facility costs are unknown, so these comparisons
make no claim about equal spending or cost effectiveness.

## Check the accounting

Use `report/diagnostics/index.json` to find each program's tables. Match
the inventory, parameter set and replicate before summing across operations.

- In `afo_operation_budgets`, add `final_tn_direct_runoff_kg` and
  `final_tn_exported_kg` across operations. This reproduces scenario TN.
  Use the corresponding TP columns for phosphorus. Drop the `final_` prefix
  for baseline. Check that unexplained mass is near zero.
- Field export is part of the mass applied. Counting both as losses would
  count the exported mass twice. Use `afo_manure_assignments` for destinations
  and `afo_manure_bmp_effects` for extra collection where active.
- Check `report/figures/plot_index.json` in the coverage run for TP distributions.
  The [source tests](../tests/test_sources.py) check the paired draws and both
  nutrient balances across all three studies.
