# How much do the illustrative livestock sources add?

The [background study](study_stat.yaml) and the [study with two operations](study_stat_animals.yaml)
use the same 2,563 parcels, statistical model and unit delivery. Both
strategies place zero BMPs. The comparison isolates the assumed animal
sources before any treatment. It cannot estimate a facility BMP benefit.

For a separate treatment comparison, go directly to [facility and field
BMPs](treatment.md). It takes four evaluations to compare the untreated
sources, waste storage, nutrient management and the two practices together.

## Compare the baselines

Follow the [two run commands and their reports](../studies.md#livestock).
Open each `report/decision_report.json`. In the `untreated` strategy,
read `metrics` → pollutant → `1` → `baseline` → `mean`. Subtract the
background value from the value with animals. Each run's own `change`
compares identical untreated conditions.

| Metric | With animals minus background (kg/yr) |
|---|---:|
| `TN_export` | +281.46 |
| `TP_export` | +72.20 |
| `TSS_export` | −25.00 |

The difference includes direct release and the exported portion of manure
applied to receiving fields, less the background displaced by the two lots.
The small sediment decline comes from displaced background. Check
`report/diagnostics/index.json` and the [source accounting](../sources/readme.md#d14-and-d15--animal-operations-and-missing-sources)
for the components.

## Optional comparison

Repeat the subtraction within PLET/RUSLE using [background](study_plet.yaml)
and [background plus animals](study_plet_animals.yaml). Use the
[optional catalog](../research/studies.csv) for output paths. Keep the
two formulations separate so that a change in background model cannot
be mistaken for an animal contribution.

The operations, animal counts and manure destinations are illustrative.
A farm-specific treatment study would need verified facility locations,
animal inventories, lot areas, manure handling and receiving fields.

Test [local rainfall, alternative diets and different herd sizes](../empirical/livestock/climate/readme.md) with the same treatment strategies.
