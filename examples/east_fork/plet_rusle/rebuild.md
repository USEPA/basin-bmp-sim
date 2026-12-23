# East Fork PLET inputs

Use this check to trace watershed parameters back to workbook tables.
It verifies input reconstruction. Local observations would be needed to
assess prediction accuracy.

## Rebuild and check the distributed packages

Run after [installation](../../../readme.md#install) from the repository
root with a fresh output directory.

```bash
python -m utils.rebuild_east_fork_plet outputs/rebuilt_plet
python -m pytest scripts/test_water_quality_integration.py -k effective_inputs
```

The [offline rebuild](../../../utils/rebuild_east_fork_plet.py) reads HUC
polygons and the [workbook](reference/EastFork_plet_inputs.xlsx) (SHA-256
`8ae5ebb0069f3eff95f332215f96c51eb5d4b7149a162b3674ba888097b69fba`).
It writes `rainfall_reconstruction.csv` plus `huc_parameters.gpkg` under
`deterministic/` and `stochastic/`. Pytest rebuilds in temporary storage and
compares parameter rows and effective parcel chemistry. File timestamps
can vary.

The stochastic ranges use deterministic climate, soil, erosion and
chemistry values as their centers. Urban categories stay fixed. The original parcel and domain
files keep their assignments, eligibility and overrides. HUC values
override generic defaults. Conflicting parcel-specific concentrations
require review. Each parcel inherits one HUC's inputs, even the 143 of
2,563 parcels with less than 75% inside their assigned HUC.

## Effective chemistry

Entries are TN / TP in mg/L. The new pairs give both deterministic inputs and stochastic medians. Earlier packages assigned groundwater values to surface runoff and zero to groundwater.

| Dominant class | Parcels | Earlier surface | Current surface | Current groundwater |
|---|---:|---:|---:|---:|
| Cropland | 2,435 | 1.44 / 0.063 | 1.90 / 0.30 | 1.44 / 0.063 |
| Pastureland | 76 | 1.44 / 0.063 | 4.00 / 0.30 | 1.44 / 0.063 |
| Forest | 28 | 0.11 / 0.009 | 2.42 / 0.21 | 0.11 / 0.009 |
| Urban | 24 | 1.50 / 0.063 | Nine category calculations | 1.50 / 0.063 |

- **Nonurban.** Table 7 supplies runoff and 7a groundwater concentrations.
  All 18 HUCs report zero manure months on crops and pasture. [Livestock](../livestock/readme.md)
  is separate. RUSLE supplies sediment on 2,539 parcels despite zero
  surface TSS placeholders. No parcel uses undefined `user_defined` curve numbers.
- **Urban.** All 24 parcels use soil group B. Calculate runoff separately
  for nine categories per HUC using workbook shares, curve numbers,
  impervious fractions and event mean concentrations. Groundwater uses
  a pervious area fraction of 0.4565. Replacing generic RUSLE reduces urban
  TSS at unit delivery from 9,273,677.49 to 86,126.73 kg/yr. The
  [integration checks](../../../scripts/test_water_quality_integration.py)
  reconstruct these loads.

## Rainfall review

The workbook supplies event depth, annual precipitation and rainy days. It identifies only the ratio of the rainfall correction to the runoff-day fraction. The reconstruction searches 0.001 increments and retains the original selections. Sixteen HUCs have one matching pair on the specified grid. Two have **31 valid pairs each**, all with a ratio of 2. The nearest four HUCs with unique grid solutions inform the selected pairs through inverse-distance weighting of their centroids.

| HUC12 | Assigned parcels | Rainfall correction | Runoff-day fraction | Effective days/yr | Days/yr across valid pairs |
|---|---:|---:|---:|---:|---:|
| 050902021005 | 232 | 0.870 | 0.435 | 65.48 | 63.22–67.74 |
| 050902021101 | 281 | 0.874 | 0.437 | 66.50 | 63.91–68.48 |

Both sets of candidates range from (0.840, 0.420) to (0.900, 0.450). Effective days equal rainy days times the runoff-day fraction. The spread affects annual runoff and infiltration even with the same event depth. Independent forcing records would be needed to select the actual factors. The stochastic envelopes vary event depth, rainy days and the runoff-day fraction independently. They describe sensitivity and need not satisfy the fixed rainfall identity in every draw.
