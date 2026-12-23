# East Fork BMP examples

[Run one of three comparisons](studies.md) after [installation](../../readme.md#install).
Each tests a different decision about best management practices (BMPs) in
the East Fork Little Miami River watershed. The three studies use 200 annual
model evaluations. Each can run on its own.

| Decision | What the supplied runs show | Evaluations |
|---|---|---:|
| [Watershed](watershed/uncertainty.md) · Can a complete plan meet both nutrient targets for $600,000? | Two of three mixed plans with 300 placements fit the gross cost limit. None of their 24 outcomes met both targets. | 72 |
| [Fivemile](monitoring/readme.md) · Where does an $87,990 cover crop payment budget help? | Restricting offers to 75 of 309 crop units increased phosphorus avoided in that group and decreased it across all units. | 64 |
| [Livestock](livestock/treatment.md) · Where does treatment reduce nutrient loss? | Under the assumed manure handling, most of the phosphorus benefit came from reduced lot runoff. Field management reduced losses on receiving land. | 64 |

**Read results as annual exports from the modeled sources.** A change of
−10 kg/yr means 10 kg/yr avoided. The watershed study covers 2,563 parcels
on 38.03% of the domain. Fivemile overlaps those parcels. Livestock uses a
separate baseline. Keep the totals separate. Check [reporting boundaries](empirical/boundaries/endpoints.csv)
before comparing exports with station data or regulatory allocations.

## Find a study

Filter the [catalog](studies.csv) by `role`. Start with `core`. The
[research guide](research/readme.md) explains the optional studies,
quality checks and reference runs. The [empirical guide](empirical/readme.md)
shows which assumptions have local support.

| If the conclusion depends on… | Check |
|---|---|
| Land or loading | [Cultivated area](data/watershed/readme.md) and [background rates](watershed/uncertainty.md) |
| Treatment or price | [Deep phosphorus](fivemile/deep.md) and [payments](empirical/results/price_precision.md) |
| Manure handling | [Collection and transfer](livestock/treatment.md) and [regional counts](livestock/inventory.md) |
| Number of draws | [Simulation precision](research/monte_carlo.md) |

## Four original controls

These self-contained studies reproduce the original model comparisons.
Keep each folder intact. See the [reference guide](docs/watershed_reference.md)
for diagnostics and the [manifest](evidence/baseline_files.csv) for file checksums.

| Model | Fixed inputs | Stochastic inputs |
|---|---|---|
| Statistical | [Study](statistical/deterministic/study.yaml) · [Formulation](statistical/deterministic/formulation.yaml) | [Study](statistical/stochastic/study.yaml) · [Formulation](statistical/stochastic/formulation.yaml) |
| PLET/RUSLE | [Study](plet_rusle/deterministic/study.yaml) · [Formulation](plet_rusle/deterministic/formulation.yaml) | [Study](plet_rusle/stochastic/study.yaml) · [Formulation](plet_rusle/stochastic/formulation.yaml) |

## Directory guide

| Task | Where to look |
|---|---|
| Choose an experiment | [Watershed](watershed/readme.md), [Fivemile](fivemile/readme.md), [monitoring](monitoring/readme.md), [livestock](livestock/readme.md) |
| Compare programs | [Equal budgets](equal_budget/readme.md), [mixed practices](fivemile/decisions.md), [matched fields](fivemile/factorial/readme.md), [joint targets](fivemile/attainment/readme.md) |
| Trace an input | [Data files](data/readme.md), [eligibility](eligibility.md), [response](science/readme.md), [delivery](delivery.md) |
| Check an assumption | [Evidence](evidence/readme.md), [landscape](landscape/readme.md), [sources](sources/readme.md), [transport](transport/readme.md), [practices](practices/readme.md) |
| Interpret results | [Pilot](fivemile/pilot/readme.md), [payment rules](fivemile/costs/programs.md), [cost per kilogram](fivemile/costs/cost_report.md), [sensitivities](empirical/results/sensitivity.csv), [limitations](evidence/interpretation.md) |
| Extend or verify | [Optional workflows](research/workflows.md), [tools](tools/), [reproduction](research/reproduction.md) and [tests](tests/) |
