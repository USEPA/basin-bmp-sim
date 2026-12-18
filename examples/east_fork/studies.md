# Run the four East Fork studies

After [installation](../../readme.md#install), run the commands below from
the repository root. Each output directory must be fresh. If you ran the
watershed preview already, skip the first pair of commands. Each section
uses the same commands in Bash and PowerShell.

## Watershed

```bash
basin-bmp-run examples/east_fork/watershed/study.yaml outputs/east_fork/watershed
basin-bmp-report outputs/east_fork/watershed
```

Compare the [three placement strategies](watershed/readme.md) using 36
evaluations. This study keeps summary statistics and sampled trajectories.

## Fivemile Creek

```bash
basin-bmp-run examples/east_fork/fivemile/study.yaml outputs/east_fork/fivemile
basin-bmp-report outputs/east_fork/fivemile
```

Compare [three practices under one budget](fivemile/readme.md) using 48
evaluations. The detailed records retain each inventory and outcome.

## Livestock

```bash
basin-bmp-run examples/east_fork/livestock/study_stat.yaml outputs/east_fork/livestock_background
basin-bmp-report --diagnostics outputs/east_fork/livestock_background
basin-bmp-run examples/east_fork/livestock/study_stat_animals.yaml outputs/east_fork/livestock_animals
basin-bmp-report --diagnostics outputs/east_fork/livestock_animals
```

Compare [two untreated baselines](livestock/readme.md) using one evaluation
each. The reports include diagnostic tables for checking the mass balance.

## Check the outputs

Open `report/decision_report.json` inside each output directory. The
watershed study reports the pooled mean under `change.pooled.mean`.
The detailed studies report `change.mean`. In the livestock pair, compare
`baseline.mean` **between** runs. Within either run, `change.mean` is zero.

Keep each study directory together with its manifests, runs and report.
The [default list](studies.csv) records paths, expected evaluation counts
and SHA-256 digests computed with LF line endings. For larger comparisons
use the [optional catalog](research/studies.csv) and [research guide](research/readme.md).
