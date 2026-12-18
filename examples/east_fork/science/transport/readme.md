# Where does the practice ranking change?

Run any row from the repository root after installation. Each study compares
no-till (329), cover crops (340) and nutrient management (590) on the same
ten whole fields, totaling 200.92 ha. Each alternative treats all ten
fields. The models cover 2,563 parcels. These controls omit animal
operations and failures so changes in management or failure do not
obscure the effect of the substitution.

| Study | Load model | Response credited |
|---|---|---|
| [Statistical control](study_statistical.yaml) | Statistical | All three statistical pathways |
| [Surface only](study_statistical_surface.yaml) | Statistical | Original surface coefficients only |
| [Substituted surface coefficients](study_plet_surface.yaml) | Statistical | PLET surface coefficients only |
| [PLET/RUSLE](study_plet_rusle.yaml) | PLET/RUSLE | PLET response with unit sediment delivery |

```bash
basin-bmp-run examples/east_fork/science/transport/study_statistical_surface.yaml outputs/surface
basin-bmp-report outputs/surface --diagnostics
```

Use the [matched physical strategies](../matched/readme.md) and compare
the inventory hash for each practice across the four cases. The three
practices have different prices and separate hashes. The scientific base
seed is 1234. Each case uses one inventory, one parameter set and one
replicate per practice. This comparison isolates mechanisms on the selected
fields. It cannot establish how often a practice would win on new draws.

To compare all four studies, save each run under
`outputs/models/<case>`, using the part of the filename between
`study_` and `.yaml` as the case name. The reader checks the physical
inventories and verifies each study against its original YAML.

```python
from pathlib import Path
from examples.east_fork.tools.delivery import read_model_comparison

comparison = read_model_comparison(Path("outputs/models"))
comparison.to_csv("outputs/models.csv", index=False)
```

In `outputs/models.csv`, find the case and practice code. To trace a value,
read `runs/<strategy>/stream.sqlite` inside the corresponding study. For each pollutant
the baseline and scenario are domain totals at outlet 1. Avoided kg/yr
equals the negative of the stored change. Only the treated hosts contribute
to that difference. Ranks use this signed quantity and treat differences
within 1e-9 kg/yr as ties. Successive differences depend on the order above.

An exposure fraction of one records each complete pathway without changing
the coefficient. The exposure table provides eligible, removed and
residual mass, including negative removal. The PLET surface ledger
apportions these diagnostics between runoff and sediment-bound mass using
the recorded initial sediment and surface rates. That partition is for
interpretation only. No second delivery factor enters the ranking.

## Change a pathway or reporting point

The [transport comparison](../../transport/readme.md) uses the first and
last controls above plus eight whole-host variants. The command below
prepares both controls, the eight variants and all 24 crop studies without running any
annual evaluations. Use a fresh directory. Keep each input directory
together when moving it.

```bash
python -m examples.east_fork.tools.cases transport outputs/transport_inputs
basin-bmp-run outputs/transport_inputs/inputs/study_ceap_deep.yaml outputs/deep_n
basin-bmp-run outputs/transport_inputs/crop_studies/inputs/study_TP_tile_high_mapped.yaml outputs/mapped_p
basin-bmp-report outputs/mapped_p --diagnostics
```

The two individual runs illustrate separate cases. For a full reconciliation,
run all 34 studies in `outputs/transport_inputs/studies.csv` using the
listed destinations. Then run
`python -m examples.east_fork.tools.cases transport outputs/transport_inputs --collect`.
The 480 host contributions in `host_impacts.csv` must sum to the corresponding
48 outlet reductions in `evaluator.csv`.

The preparation step uses the framework generator to identify the ten
fields. Seven statistical studies change the allocation of one nutrient
on those fields alone. One PLET study applies HUC sediment delivery inside
the source formulation. The full run verifies each saved physical inventory
against the original draw.

The separate crop studies split the 162.00 cultivated hectares at HUC and
predicted tile boundaries into 21 disjoint units. Each unit is fully treated.
The ten case and pollutant combinations each have an ordinary response and
a zero-deep-response control. Four more TP cases apply the drainage proxy
only on flagged pieces. Each study models a single pollutant so the shared
nutrient delivery coefficient can take a different value for TN and TP.
The regional, one-day and lake outlets are parallel accounting points.
The Harsha cases bracket a mixed drainage area with two assignments.
They do not simulate reservoir dynamics or predict a measured station load.

These cropped statistical runs describe treatment response. Use the
[practice comparison](../../practices/readme.md) for its own priced units.
PLET crop-area values remain proportional allocations of whole-field
results because the cropped pieces lack separate PLET inputs.
