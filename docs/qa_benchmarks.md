# Annual benchmarks and empirical checks

The annual evaluators screen realized parcel rates and water depths before any practices are applied. Both screens work without detailed diagnostics. A warning preserves the underlying values and does not constrain a draw, recalibrate the model or remove an evaluation.

## Check parcel rates against local evidence

Add an optional block to the annual **model configuration**. The following synthetic limits demonstrate the format. Select site-specific values before running a study.

```yaml
load_bounds_kg_ha_yr:
  TN: [0.0, 25.0]
  TP: [0.0, 3.0]
```

Each range has exactly two finite, nonnegative limits in ascending order. Both endpoints are included. Use a modeled pollutant once, including aliases. Missing pollutants receive an informational `annual.load_bounds.unchecked` finding. There are no default empirical bounds.

Choose limits for the **annual untreated parcel load in kg/ha/yr**, summed across pathways and including any modeled manure and feedlot contributions. This is the quantity used before the parcel-to-outlet delivery factors. Record the source, monitoring period, site selection, pollutant definition and spatial support of the limits with the study. A basin-wide concentration, a treated-plot yield and a single extreme storm each have different support. A single interval applies across the full modeled parcel domain. If that interval would conflate unlike land uses, review the detailed parcel outputs by stratum.

`annual.load_bounds.TN` and corresponding entries for other pollutants report the number of parcels outside the range per evaluation. The warning context identifies the parcel with the largest departure within the first flagged evaluation. The sum counts repeated parcel evaluations. It does not estimate the number of distinct affected properties or independent observations. A value outside an empirical interval can be expected, particularly for a percentile interval.

## Screen water depths

In PLET/RUSLE, `annual.hydrology` counts parcels where annual runoff plus infiltration exceeds corrected annual precipitation. The native nutrient calculation supplies the actual depths, including calibrated multipliers and any urban category weighting. The screen reuses those depths and makes no new draws. With the representative rainfall input, corrected precipitation is average event rainfall times rain days times the runoff-day fraction. The annual forcing alternative uses annual rainfall times its correction fraction.

The equations estimate runoff and infiltration separately. An exceedance calls for review of the forcing, infiltration fractions and multipliers. It does not establish an accounting error. The comparison allows absolute roundoff of 1e-10 inch/year or relative roundoff of 1e-10, whichever is larger. `annual.hydrology.max_excess` reports the largest positive excess beyond tolerance in inches/year, or zero. These checks cover the baseline parcel equations. They exclude separate direct feedlot calculations. A replacement nutrient kernel that does not supply water depths receives an informational finding. The statistical formulation has no corresponding hydrology calculation.

## Run the numerical experiments

From the repository root after installation, run the following command.

```bash
python -m pytest tests/test_qa_benchmarks.py tests/test_independent_science_checks.py tests/test_nested_wetland_delivery.py tests/test_persistent_annual_draws.py
```

The [one-hectare experiments](../tests/test_qa_benchmarks.py) use the same physical scenario in both formulations. A curve number of 100 yields one inch of runoff per one-inch event. Four rain days and a runoff-day fraction of 0.5 give two effective events. Over one hectare, 0.0508 m of runoff carries 508,000 L of water. At 10 mg N/L this is **5.08 kg N/yr**. The statistical formulation receives that rate directly. Groundwater contributes zero nitrogen and delivery is unity unless specified.

| Condition | Expected outlet nitrogen in kg/yr |
|---|---:|
| No BMP, zero efficiency, complete wetland bypass or complete failure | 5.08 |
| Full treatment with 100% efficiency | 0 |
| Two successive 50% treatments | 1.27 |
| Zero nutrient delivery | 0 |
| Signed efficiency of −25% | 6.35 |
| Two one-hectare parcels and a downstream wetland treating both at 50% | Upstream stays at 5.08. Downstream falls from 10.16 to 5.08. |

The suite also changes evaluation seeds in deterministic cases, checks that a shared uncertain landscape preserves both baseline gauges across different inventories and confirms that redrawing that landscape can change their loads. The [two-acre experiments](bundled_models/independent_checks.md) independently check sediment and nutrient masses, abstraction, infiltration, delivery and partial performance. [Nested outlet tests](../tests/test_nested_wetland_delivery.py) cover branched networks and successive wetlands. [Shared-draw tests](../tests/test_persistent_annual_draws.py) separate landscape and response draws.

Passing these tests demonstrates agreement with specified equations in controlled cases. External validation requires independent model exports or observations with aligned source coverage, spatial scale, accounting points and periods.
