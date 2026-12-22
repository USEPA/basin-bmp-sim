# Where the studies get their inputs

Each study resolves its paths relative to the YAML file that declares them.
Keep the East Fork directory together when running the three applications.

| Study | Inputs |
|---|---|
| [Watershed](../watershed/study_cultivated.yaml) | The [cultivated formulation](../watershed/formulation_cultivated.yaml) uses [split source units](watershed/readme.md), gross practice costs and the statistical response table. |
| [Fivemile](../monitoring/study.yaml) | Three existing [strategies](../science/strategies/) and one restricted offer use [nested reporting groups](monitoring/readme.md), 309 crop units and [payments](../equal_budget/payments.csv). |
| [Livestock](../livestock/readme.md) | [Regional source and receiver areas](livestock/readme.md) and a separate [pasture inventory](livestock/pasture/readme.md) support four studies and three derived comparisons. |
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
used to verify the controls. No external data assembly is required for the three core studies.
