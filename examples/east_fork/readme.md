# East Fork BMP examples

[Run the three comparisons](studies.md) from the repository root after
[installation](../../readme.md#install). Each works independently with the
installed annual model. All three together require 200 annual evaluations.

| Decision | Reporting boundary | First comparison | Evaluations |
|---|---|---|---:|
| Can a plan meet both nutrient targets within $600,000? | [Watershed](watershed/uncertainty.md) · cultivated units plus untreated land on the represented parcels | Mixed and cover crop plans, including complete costs | 72 |
| Does restricting enrollment help near a monitoring site? | [Fivemile](monitoring/readme.md) · 309 crop units, including a provisional lower group of 75 | Uniform and restricted offers at $87,990 | 64 |
| How much does treatment change direct and field exports? | [Livestock](livestock/treatment.md) · three regional animal sources and receiving land | Storage, field management and both against assumed current conditions | 64 |

**Read the sign and the boundary first.** A negative change in kg/yr means
a reduction. Avoided mass has the opposite sign. The original 2,563
parcels cover 38.03% of East Fork. Fivemile overlaps this area. Livestock
accounting uses its own baseline. Keep these totals separate. See the
[endpoint table](empirical/boundaries/endpoints.csv) before comparing
to a station, allocation or other study.

## Find a study

Filter the [catalog](studies.csv) by `role`. Start with `core`. The
[research guide](research/readme.md) identifies extensions, mechanism
checks and portable references. The [empirical guide](empirical/readme.md)
pairs the alternative inputs with their references. The [generated
workflows](research/workflows.md) cover new designs outside the catalog.

| If the result depends on… | Check first |
|---|---|
| Cropped area or background loading | [Input construction](data/watershed/readme.md) and [likelihood of meeting a target](watershed/uncertainty.md) |
| Practice response or the offer price | [Deep phosphorus response](fivemile/deep.md) and [funding](empirical/results/price_precision.md) |
| Collection and land application | [Manure recovery](livestock/treatment.md) and [stock records](livestock/inventory.md) |
| Simulation precision | [What the repeats estimate](research/monte_carlo.md) |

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
