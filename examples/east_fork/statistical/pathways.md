# East Fork statistical background pathways

The two reference studies split each parcel's annual background rate
across three routes **before treatment**. The deterministic study fixes
the total and the stochastic study draws it. Both `formulation.yaml`
files use the same [fractions](../../../docs/bundled_models/input_output_reference.md#statistical-background-pathways).

| Constituent | Surface | Shallow subsurface | Deep subsurface | Fixed total (kg/ha/yr) |
|---|---:|---:|---:|---:|
| TN | 30% | 40% | 30% | 25 |
| TP | 30% | 40% | 30% | 1.3 |
| TSS | 100% | 0% | 0% | 250 |

For a fully treated hectare, cover crops remove **150 kg of suspended
solids per year** (250 × 60%). Applying the nutrient split instead gives
60 kg/yr (75 × 60% + 100 × 15% + 75 × 0%). The input mass stays the same.
Only its exposure to different practice efficiencies changes.

The nutrient splits are illustrative. Crediting subsurface sediment
would require evidence of transport into drains and the fraction carried.
Here those efficiency rows act on zero sediment. Downstream delivery and
[livestock loads](../livestock/readme.md) are separate calculations.

Run the following from the repository root to check both parameterizations.

```bash
python -m pytest examples/east_fork/tests/test_loads.py -k background_partition
```

At scientific seed 42, the check verifies the nutrient split and
surface sediment totals across all 2,563 parcels using the original
aggregate rate distributions and random streams.
