# East Fork BMP examples

Start with the [four short runs](studies.md#four-short-runs) to learn how to read
a report, or choose one of the [three BMP comparisons](studies.md#three-bmp-comparisons).
The numbers below count annual evaluations. All seven runs use the installed
framework and packaged annual model.

| Area | Introduction · [default list](studies.csv) | BMP decision · [selected research studies](research/studies.csv) |
|---|---|---|
| East Fork | [How much can modeled exports vary?](watershed/readme.md) · 36 | [Which plans meet both nutrient targets within budget?](watershed/uncertainty.md) · 72 |
| Fivemile Creek | [What does the same payment cap buy?](fivemile/readme.md) · 48 | [Does targeting help locally and across all crops?](monitoring/readme.md) · 64 |
| Livestock | [Full collection](livestock/readme.md) · 32 and [pasture management](data/livestock/pasture/readme.md) · 4 | [Treat facility runoff, receiving fields or both?](livestock/treatment.md) · 64 |

The introductions total 120 evaluations. The three comparisons total 200
and are included in the research catalog. For the effects of different
assumptions, see the [empirical findings and cases](empirical/readme.md).

## Run the watershed preview

After [installation](../../readme.md#install), run from the repository
root using a fresh output directory.

```bash
basin-bmp-run examples/east_fork/watershed/study.yaml outputs/east_fork/watershed
basin-bmp-report outputs/east_fork/watershed
```

Open `report/decision_report.json` under the output directory. Compare
`mixed_100` with `mixed_300` for the effect of allowing more placements.
Negative `change` means lower modeled export in kg/yr. The [watershed guide](watershed/readme.md)
explains how to read the variance breakdown.

**Keep the source areas separate.** The 2,563 East Fork parcels cover
38.03% of the watershed. Fivemile represents a crop footprint within the
watershed. Adding the two results would double count sources. The [livestock studies](livestock/readme.md)
use separate East Fork subwatershed and pasture inputs. They estimate
conditional source exports. Monitoring station delivery remains unresolved.

## Find a study

| I want to… | Guide | Catalog | Runs |
|---|---|---|---:|
| Try the examples | [Commands and expected results](studies.md) | [studies.csv](studies.csv) | 4 |
| Compare designs, controls and uncertainty | [Research questions](research/readme.md) | [research/studies.csv](research/studies.csv) | 76 |
| Test alternative inputs against the same designs | [Empirical checks](empirical/readme.md) | [empirical/cases.csv](empirical/cases.csv) | 9 |

Pass the path in `study` or `configuration` to `basin-bmp-run`. Use the
corresponding `output` for both commands and any `report_flags` for
`basin-bmp-report`. The [empirical cases](empirical/cases/) each contain
one runnable configuration. The remaining YAML files outside the catalogs
define inputs or analyze existing output.

## Four original controls

The [watershed reference](docs/watershed_reference.md) covers diagnostics,
retention, inventory reuse and the larger uncertainty experiment. The four
portable configurations each include the files needed to run that folder
on its own. Keep their local reference documents and data together. The
[baseline manifest](evidence/baseline_files.csv) records the role and
checksum of each control file.

| Model | Fixed inputs | Stochastic inputs |
|---|---|---|
| Statistical | [Study](statistical/deterministic/study.yaml) · [Formulation](statistical/deterministic/formulation.yaml) | [Study](statistical/stochastic/study.yaml) · [Formulation](statistical/stochastic/formulation.yaml) |
| PLET/RUSLE | [Study](plet_rusle/deterministic/study.yaml) · [Formulation](plet_rusle/deterministic/formulation.yaml) | [Study](plet_rusle/stochastic/study.yaml) · [Formulation](plet_rusle/stochastic/formulation.yaml) |

## Directory guide

| Task | Where to look |
|---|---|
| Run a scenario | [Watershed](watershed/readme.md), [Fivemile](fivemile/readme.md), [monitoring](monitoring/readme.md) or [livestock](livestock/readme.md) |
| Compare enrollment rules | [Equal budgets](equal_budget/readme.md), [mixed programs](fivemile/decisions.md), [matched fields](fivemile/factorial/readme.md) and [joint targets](fivemile/attainment/readme.md) |
| Trace a model input | [Shared data](data/readme.md), [eligibility](eligibility.md), [load and response experiments](science/readme.md) and [delivery](delivery.md) |
| Check an assumption | [Decision register](evidence/readme.md), [landscape](landscape/readme.md), [sources](sources/readme.md), [transport](transport/readme.md) and [practice costs](practices/readme.md) |
| Compare sensitivity results | [Input evidence](empirical/evidence.csv), [reported means](empirical/results/sensitivity.csv), [budget and price checks](empirical/results/price_precision.md) and [livestock inventory](livestock/inventory.md) |
| Interpret a comparison | [Fivemile pilot](fivemile/pilot/readme.md), [offer rules and payments](fivemile/costs/programs.md), [cost per kilogram](fivemile/costs/cost_report.md) and [interpretation limits](evidence/interpretation.md) |
| Prepare a new design or run checks | [Optional workflows](research/workflows.md) explain the [tools](tools/). Run the [tests](tests/) from the repository root with `python -m pytest examples/east_fork/tests`. |
