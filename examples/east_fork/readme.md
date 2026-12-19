# East Fork BMP examples

Choose one question or work down one column. The [four short runs](studies.md#four-short-runs)
introduce the framework in 86 annual evaluations. For a demonstration of
BMP decisions, go straight to the [three comparisons](studies.md#three-bmp-comparisons)
in 140 evaluations. Each comparison runs independently with the packaged
annual model. The livestock introduction uses two runs.

| Area | Introduction · [default list](studies.csv) | BMP decision · [selected research studies](research/studies.csv) |
|---|---|---|
| East Fork | [How much can modeled exports vary?](watershed/readme.md) · 36 | [Which plans meet both nutrient targets within budget?](watershed/uncertainty.md) · 72 |
| Fivemile Creek | [What does the same payment cap buy?](fivemile/readme.md) · 48 | [Does targeting help locally and across all crops?](monitoring/readme.md) · 64 |
| Livestock | [How much do animal sources add?](livestock/readme.md) · 1 + 1 | [Treat facility runoff, receiving fields or both?](livestock/treatment.md) · 4 |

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
watershed. Adding the two results would double count sources. The animal
operations are illustrative. These examples demonstrate a method and
do not predict monitoring station loads.

## Four original controls

The [watershed reference](docs/watershed_reference.md) covers diagnostics,
retention, inventory reuse and the larger uncertainty experiment. The four
portable configurations retain their original inputs.

| Model | Fixed inputs | Stochastic inputs |
|---|---|---|
| Statistical | [Study](statistical/deterministic/study.yaml) · [Formulation](statistical/deterministic/formulation.yaml) | [Study](statistical/stochastic/study.yaml) · [Formulation](statistical/stochastic/formulation.yaml) |
| PLET/RUSLE | [Study](plet_rusle/deterministic/study.yaml) · [Formulation](plet_rusle/deterministic/formulation.yaml) | [Study](plet_rusle/stochastic/study.yaml) · [Formulation](plet_rusle/stochastic/formulation.yaml) |

## Go further

- [Evidence and 20 optional case configurations](empirical/readme.md) covering payments, field loads, practice response, wetlands and livestock
- [Fivemile program comparison](fivemile/decisions.md) with mixed practices, prior use, matched land and a check on targeting
- [Fivemile uncertainty interactions](fivemile/factorial/readme.md) and [joint nutrient targets](fivemile/attainment/readme.md)
- [Livestock inventory uncertainty](livestock/inventory.md) and sensitivity to missing herds
- [Input locations](data/readme.md), [scientific evidence](evidence/readme.md) and [interpretation limits](demonstration/evidence.md)
- [Optional studies and previous experiments](research/readme.md)
