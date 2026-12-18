# East Fork BMP examples

Start with one question. Each example uses the installed framework and
packaged annual models. The studies run independently from the repository
root. The [run guide](studies.md) covers all four runs in the [default list](studies.csv).

| Question | What changes? | Evaluations |
|---|---|---:|
| [Watershed](watershed/readme.md) · How much can modeled exports vary? | Placement limit, practice mix, field loads, failures and BMP response | 36 |
| [Fivemile Creek](fivemile/readme.md) · What does the same budget buy? | No-till, cover crops or nutrient management on 309 crop units | 48 |
| [Livestock](livestock/readme.md) · How do animal sources enter the load balance? | Two untreated baselines, with and without illustrative operations | 1 + 1 |

## Run the watershed preview

After [installation](../../readme.md#install), choose a fresh output directory.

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

- [Watershed uncertainty](watershed/uncertainty.md) with fixed-plan, fixed-science and model comparisons
- [Fivemile program comparison](fivemile/decisions.md) with mixed practices, prior use, matched land and a check on targeting
- [Fivemile monitoring](monitoring/readme.md) with paired stream samples and a comparison of local and total benefits from cover crops
- [Fivemile uncertainty interactions](fivemile/factorial/readme.md) and [joint nutrient targets](fivemile/attainment/readme.md)
- [Livestock BMPs](livestock/treatment.md) at facilities and on receiving fields, and [sensitivity to missing herds](livestock/inventory.md)
- [Input locations](data/readme.md), [scientific evidence](evidence/readme.md) and [interpretation limits](demonstration/evidence.md)
- [Optional studies and previous experiments](research/readme.md)
