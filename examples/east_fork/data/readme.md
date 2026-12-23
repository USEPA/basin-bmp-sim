# Where the studies get their inputs

No downloads are needed for the [three comparisons](../studies.md).
Start with the study YAML. Follow `evaluation` to the experiment and
`input_files.model_config` to the formulation. Each relative path starts
at the file that declares it. Strategy settings determine what gets
installed. The formulation determines what happens to the pollutant load.

| Study | What the inputs control |
|---|---|
| [Watershed](../watershed/study_cultivated.yaml) | [Split land units](watershed/readme.md) define chargeable area. The [formulation](../watershed/formulation_cultivated.yaml) keeps untreated land in the baseline. [Sensitivity cases](../watershed/uncertainty.md) vary loads, eligibility and delivery. |
| [Fivemile](../monitoring/study.yaml) | Three [uniform offers](../science/strategies/) and one restricted offer use the same [payments](../equal_budget/payments.csv). [Reporting groups](monitoring/readme.md) track where the benefits occur. [Other programs](../fivemile/decisions.md) vary the mix and [prior use](fivemile/readme.md). |
| [Livestock](../livestock/treatment.md) | [Regional lots and receiving fields](livestock/readme.md) track manure. The [pasture inventory](livestock/pasture/readme.md) has a separate boundary. |
| [Background checks](../science/sources/readme.md) | [Source inputs](sources/) use the fixed statistical and PLET/RUSLE controls. The [managed scenario](../science/sources/study_managed.yaml) substitutes [surface rates](sources/managed_parcels.gpkg). |

To trace a parameter, start with the [decision register](../evidence/decision_register.csv).
The [empirical cases](../empirical/cases/) test alternative [loads](../empirical/loads/readme.md),
[responses](../empirical/response/readme.md) and [payments](../empirical/fivemile/readme.md).
The [livestock checklist](../empirical/livestock/readme.md) identifies missing
records. Use the [baseline](../evidence/baseline_files.csv) and
[supplementary](../evidence/supplementary_inputs.csv) checksums to verify inputs.
