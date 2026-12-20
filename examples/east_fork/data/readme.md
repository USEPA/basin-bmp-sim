# Where the studies get their inputs

Each study resolves its paths relative to the YAML file that declares them.
Keep the East Fork directory together when using the short examples.

| Study | Inputs |
|---|---|
| [Watershed](../watershed/study.yaml) | The [preview evaluation](../watershed/evaluation.yaml) uses the original [stochastic formulation](../statistical/stochastic/formulation.yaml) and its local parcel, cost and response data. |
| [Fivemile](../fivemile/study.yaml) | Three existing [strategies](../science/strategies/) use the [equal-budget evaluation](../equal_budget/evaluation.yaml), crop units and [payments](../equal_budget/payments.csv). |
| [Livestock](../livestock/readme.md) | [Regional source and receiver areas](livestock/readme.md) and a separate [pasture inventory](livestock/pasture/readme.md) support seven comparisons. |
| [Background sources](../science/sources/readme.md) | The [shared source inputs](sources/) reference the fixed statistical and PLET/RUSLE data. The separate [managed case](../science/sources/study_managed.yaml) uses the same statistical strategy with a [modified parcel input](sources/managed_parcels.gpkg). |

For the expanded [watershed experiments](../watershed/uncertainty.md),
see [adoption, load groups, prices and delivery](watershed/readme.md).
The [Fivemile program comparison](../fivemile/decisions.md) adds
[mixed offers and two prior-use scenarios](fivemile/readme.md).
The [monitoring study](../monitoring/readme.md) adds [crop groups and stream samples](monitoring/readme.md).
The [livestock BMP studies](../livestock/treatment.md) isolate animal
sources using [three East Fork subwatersheds and their mapped cropland](livestock/readme.md).

For the [empirical comparisons](../empirical/readme.md), start with
[one case](../empirical/cases/) and follow its paths to the relevant
[load](../empirical/loads/readme.md), [response](../empirical/response/readme.md),
or [payment](../empirical/fivemile/readme.md) inputs. The [livestock records](../empirical/livestock/readme.md) describe field verification. Each case uses the original control inputs wherever possible.

The [decision register](../evidence/decision_register.csv) identifies
assumptions and supporting sources. The [supplementary inputs](../evidence/supplementary_inputs.csv)
and [baseline files](../evidence/baseline_files.csv) record the files and checksums
used to verify the controls. No external data assembly is required for the four runs.
