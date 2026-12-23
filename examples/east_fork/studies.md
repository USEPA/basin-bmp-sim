# Three BMP comparisons

After [installation](../../readme.md#install), run any command pair from the
repository root with a fresh output directory. In that directory, open
`report/decision_report.json` and find the program by `name` in `strategies`.

**Read the sign first.** The report gives `change` as treatment minus baseline.
A change of −100 kg/yr means 100 kg/yr avoided. TN, TP and TSS are total
nitrogen, total phosphorus and total suspended solids. Each evaluation
represents an annual outcome under the specified assumptions. The counts
below do not estimate how often an observed year will meet a target.

## Which field plans meet both targets within budget?

```bash
basin-bmp-run examples/east_fork/watershed/study_cultivated.yaml outputs/east_fork/watershed_cultivated
basin-bmp-report outputs/east_fork/watershed_cultivated
```

**None met both targets.** The [watershed study](watershed/uncertainty.md)
charges for cultivated land treated and retains loads from untreated land.
Its 2,563 parent parcels cover 38.03% of East Fork. Livestock is separate.

| Program | Mean gross cost | Mean TN avoided, kg/yr | Mean TP avoided, kg/yr | Plans within $600,000 | Both nutrient targets |
|---|---:|---:|---:|---:|---:|
| `mixed_100` | $192,978 | 10,744 | 562 | 3/3 | 0/24 |
| `mixed_300` | $589,181 | 30,747 | 1,410 | 2/3 | 0/24 |
| `cover_300` | $1,065,801 | 44,102 | 1,555 | 0/3 | 0/24 |

The number in each name counts placements. Each plan has eight outcomes
from two load maps, two practice response profiles and two failure draws.
The mean cost of `mixed_300` hides one $604,514 plan over budget.

Use `decisions.all_targets.attained` to count outcomes avoiding at least
42,000 kg TN **and** 2,500 kg TP per year. Use
`decisions.joint_budget_all_targets.attained` to require affordability too.
Restoring the [historical loading curves](data/watershed/readme.md) on the
same `mixed_300` plans gives 13/24 nutrient successes, including 7/24
within budget. The loading assumption changes the answer.

## Where does a cover crop budget help most?

```bash
basin-bmp-run examples/east_fork/monitoring/study.yaml outputs/east_fork/monitoring
basin-bmp-report outputs/east_fork/monitoring
```

**Restricting offers concentrated the benefit in the lower group.** In
[Fivemile](monitoring/readme.md), enrollment stops at an $87,990 public
payment cap. Each of four programs has two plans and eight outcomes per
plan. Compare the two cover crop programs below. Negate
`metrics.TP_export.lower.change.mean` for the first row and replace
`lower` with `all_crops` for the second.

| Mean TP avoided, kg/yr | `uniform_budget_340` | `lower_only_340` |
|---|---:|---:|
| Lower group, 75 units | 24.70 | 96.92 |
| All crops, 309 units | 123.04 | 96.92 |

The provisional lower group is already in the total. These are crop exports.
Station concentrations also depend on flow and other sources.

For nutrient management (`uniform_budget_590`), 16/16 outcomes avoid at
least 2,000 kg TN and 100 kg TP per year across all crops. Adding a
40,000 kg/yr TSS requirement gives **0/16**. To check both definitions
on the same records, run this optional command.

```bash
python -m examples.east_fork.tools.comparisons attainment outputs/east_fork/monitoring/runs/uniform_budget_590 --tss 40000
```

The separate [eight-block comparison](fivemile/deep.md) shows why the
phosphorus ranking of nutrient management and no-till depends on the
assumed response in deep flow.

## What changes at each livestock source?

```bash
basin-bmp-run examples/east_fork/livestock/study_treatment.yaml outputs/east_fork/livestock_treatment
basin-bmp-report --diagnostics outputs/east_fork/livestock_treatment
```

**Storage accounts for most of the modeled reduction.** L2 holds collection
at 50% for three regional sources. Four response profiles and four repeats
give 16 outcomes per strategy. [Local handling is unverified](data/livestock/readme.md).
The comparison assigns no treatment costs.

| L2 strategy | Mean TN export, kg/yr | Mean TP export, kg/yr | Of which, receiving land TP, kg/yr |
|---|---:|---:|---:|
| `current` | 4,979.46 | 947.12 | 77.44 |
| `storage` | 2,018.34 | 425.31 | 77.44 |
| `fields` | 4,865.08 | 921.55 | 51.87 |
| `combined` | 1,903.96 | 399.74 | 51.87 |

Read `metrics.TP_export.total.scenario.mean` for total export. Replace
`total` with `direct` or `receivers` for the two contributions. The
targets require neither nutrient to increase on receiving land.
[Collecting more manure](livestock/treatment.md) can increase field losses
even as storage reduces lot runoff. The [regional comparison](livestock/inventory.md)
uses these same records.

## Check the outputs

Look for `"status": "complete"` in `study_manifest.json` and
`report/report_manifest.json`. For livestock also check
`report/diagnostics/index.json`. The [catalog](studies.csv) gives expected
counts and report flags. See [simulation precision](research/monte_carlo.md)
before drawing conclusions from small samples.
