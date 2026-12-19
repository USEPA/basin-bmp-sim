# Annual mass and outlet checks

Both annual formulations check each evaluation before returning results, including runs with diagnostics disabled. No additional seed, simulation or full per-placement table is required. An accounting mismatch raises an error and stops publication of the affected run. A successful check reports an **absolute residual in kg/yr**. Inspect the maximum to find the largest discrepancy across evaluations.

| Check code suffix shown for TN | Quantity reconciled | Observations |
| --- | --- | --- |
| `annual.mass_balance.TN` | Baseline minus final source mass over every modeled parcel, compared with summed net BMP removals | One per evaluation |
| `annual.outlet_balance.TN` | Baseline minus final delivered mass, compared with accumulated delivery changes | One per outlet and evaluation |
| `annual.afo_balance.TN` | Production minus the sum of nutrient destinations at a mass-based animal feeding operation | Baseline and final per operation, counted once for an empty inventory |

The first two checks run for every modeled pollutant. The operation budget applies to TN and TP when mass-based manure accounting is active. A missing operation budget means no such observations were collected.

## Interpreting a discrepancy

- **Domain.** Each endpoint uses parcel area in hectares times annual loading rate in kg/ha/yr. The placement total uses net mass removed over the one-year timestep. It includes added exports from manure recovery on receiving fields. If 8 kg/yr is removed at a feedlot and recovery adds 3 kg/yr on other fields, the expected net source decrease is 5 kg/yr. A negative removal is valid.
- **Outlet.** The check compares the full endpoint calculation with the accumulated placement changes. They use the same delivery convention. A downstream wetland can leave an upstream gauge unchanged. Each gauge is checked separately because nested gauges can receive the same source mass. Outlet and source decreases can differ.
- **Operation.** Nutrient production must reconcile with off-site transfer, handling loss, field application, direct runoff, direct treatment and unused supply. Field export is part of the applied mass. Available nutrients must equal allocations. The direct and manure source accounts must also agree with the corresponding parcel pathway arrays. Diagnostic mode additionally checks and stores intermediate operation states.

For baseline mass B, final mass F and signed removal R, the domain and outlet checks require

```text
abs((B − F) − R) ≤ max(1e−8 + 1e−12 × max(abs(B), abs(F)),
                        1e−9 × max(abs(B − F), abs(R)))
```

The first term allows small roundoff when subtracting large, similar totals. The second scales with net change. Operation budgets retain the existing relative tolerance of 1e−10 and absolute tolerance of 1e−8 kg. Direct and manure rate checks use 1e−10 relative and 1e−10 kg/ha/yr absolute tolerance.

These checks test consistency. A shared input bias or error in a delivery formula can still pass. See the [independent numerical cases](bundled_models/independent_checks.md) for checks against hand-calculated loads.
