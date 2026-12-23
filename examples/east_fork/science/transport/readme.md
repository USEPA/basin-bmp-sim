# Where does the practice ranking change?

**Giving credit only for surface losses switches the phosphorus leader
from nutrient management (590) to no-till (329).** For nitrogen, switching
to PLET surface coefficients moves the lead from cover crops (340) to
590. No-till leads for sediment throughout.

Read the rows in order to isolate each change. Every practice treats the
same ten whole fields (200.92 ha) within the 2,563 modeled parcels.
The studies exclude animal operations and practice failures.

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

Run from the repository root. Check each practice's [inventory](../matched/readme.md)
hash across cases. Hashes and prices differ by practice. With scientific
base seed 1234 and one inventory, parameter set and replicate per practice,
the rankings describe these fields only.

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

In `outputs/models.csv`, rank practices by avoided kg/yr at outlet 1
(baseline minus scenario). Totals cover the domain, but only the treated
fields change. Differences within 1e-9 kg/yr count as ties. Trace each
value to `runs/<strategy>/stream.sqlite`.

Full exposure records eligible, removed and residual mass by pathway.
Negative removal means an increase. The PLET ledger splits surface mass
between runoff and sediment using initial rates. This diagnostic split
applies no further delivery loss.

## Change a pathway or reporting point

Prepare all 34 [transport studies](../../transport/readme.md) in a fresh
directory, then try two individual examples.

```bash
python -m examples.east_fork.tools.cases transport outputs/transport_inputs
basin-bmp-run outputs/transport_inputs/inputs/study_ceap_deep.yaml outputs/deep_n
basin-bmp-run outputs/transport_inputs/crop_studies/inputs/study_TP_tile_high_mapped.yaml outputs/mapped_p
basin-bmp-report outputs/mapped_p --diagnostics
```

For the full comparison, run all rows of `outputs/transport_inputs/studies.csv`
at their listed destinations, then run
`python -m examples.east_fork.tools.cases transport outputs/transport_inputs --collect`.
Sum the 480 rows in `host_impacts.csv` by case, pollutant and practice
to reproduce the 48 outlet reductions in `evaluator.csv`.

- **Whole fields.** Two controls, seven cases varying the pathways of
  one nutrient at a time and one PLET sediment adjustment reuse the ten
  fields. The collector verifies inventories against the first draw.
- **Cropped land.** Intersecting subwatersheds and predicted tile drains
  gives 21 disjoint units covering 162.00 ha. Ten single-pollutant cases
  each run with and without deep credit. Four further phosphorus cases
  apply drainage assumptions only to flagged pieces. Separate pollutants
  allow different nutrient delivery fractions. Regional, one-day stream
  and lake outlets are parallel checks. Two Harsha assignments bound mixed
  drainage without simulating a reservoir or predicting station loads.

Use the [practice comparison](../../practices/readme.md) for costs. PLET
lacks crop-specific inputs, so its crop effects are proportional shares
of whole-field results.
