# Annual source, exposure and routing checks

Both annual formulations check the same realized treatment states for every inventory. Detailed tables can remain off. The checks do not resample the model or alter any efficiency, area, load or delivery coefficient.

## Identify overlapping sources

A mass balance can close even when the baseline counts a source twice. The optional `source_provenance` block in the **annual model YAML** records what is already included in the supplied data. This example is illustrative. Use `unknown` wherever the source documentation does not resolve the question.

```yaml
source_provenance:
  background_manure: excluded
  background_feedlot: excluded
  runoff_sediment_nutrients: unknown
  delivery_losses: excluded
  efficiency_exposure: unknown
```

| Key | What the input already includes | When the check applies |
| --- | --- | --- |
| `background_manure` | Export from manure applied to receiving fields | Modeled animal operations |
| `background_feedlot` | Runoff from the same feedlots | Modeled animal operations |
| `runoff_sediment_nutrients` | Sediment-bound nutrients in surface runoff concentrations | PLET with RUSLE factors and positive sediment nutrient content for TN or TP |
| `delivery_losses` | Attenuation along the same transport segment | At least one active routing factor below one |
| `efficiency_exposure` | Hydraulic bypass or limited susceptibility in the reported reduction efficiency | Explicit exposure rules with field or wetland treatments |

For applicable components, `included` warns of possible duplication. `excluded` passes by declaration. `unknown` or an omitted key warns that the input basis needs review. This metadata applies to the whole formulation. Use `unknown` for mixed sources until their coverage can be resolved. A declaration cannot establish the scientific validity of the source data. For sediment delivery, compare the physical endpoints of each loss before judging overlap. Field erosion to stream and stream to outlet can represent distinct segments.

## Interpret exposure mass

Each `exposure.<cps>.<pollutant>.<pathway>` group describes annual mass in kg/yr entering that practice. Labels use percent encoding for spaces, dots and other special characters. The totals include only the eligible portion of the source. Direct feedlot practices have separate operation budgets. Later practices receive the current residual load, so adding all eligible or design masses across placements would count some pollutant more than once.

| Mass | Meaning |
| --- | --- |
| `eligible` | Incoming load before physical coverage |
| `outside_design`, `design` | Mass outside and inside the design |
| `explicit_design`, `implicit_design` | Portions of design mass with an exposure rule and with the original net coefficient |
| `exposed`, `bypassed`, `unaffected` | Partition of **explicit design mass only** into contacted or susceptible mass, hydraulic bypass and insusceptible mass |
| `removed`, `residual` | Signed removal and actual remaining mass across both explicit and implicit treatments |

A design covering 60% of 100 kg/yr contains 60 kg/yr. If contact is 25%, then 15 kg/yr is exposed and 45 kg/yr bypasses treatment. A conditional efficiency of 40% removes 6 kg/yr and leaves 94 kg/yr. If another 12 kg/yr of design mass has a net coefficient and no contact rule, explicit coverage across those pathways is 60/72, or 83.3%. The exposed fraction of the explicitly modeled portion remains 15/60, or 25%. The other 12 kg/yr has unknown contact.

- The `exposure_all_paths.<cps>.<pollutant>` group combines the pathway masses for each evaluation and reports mass-weighted `explicit_fraction` and `exposed_fraction`.
- Use the ratio of the **sums** of `explicit_design` and `design` for combined mass-weighted rule coverage. Positive design mass lacking a rule raises a warning when any exposure rule is enabled. Review intentional net coefficients separately.
- Divide the sum of `exposed` by the sum of `explicit_design` for combined conditional exposure. Ratios with zero denominators are undefined. Reported `explicit_fraction` and `exposed_fraction` describe each evaluation individually. Do not average ratios for groups of different mass.
- Each pathway's post-treatment mass must equal eligible mass minus the signed removal. The check reads back the updated state independently of diagnostic output. The absolute tolerance is `1e-8 + 1e-12 × |eligible|` kg/yr and the relative tolerance is `1e-9`. Either tolerance can account for floating-point roundoff. A discrepancy beyond both stops evaluation.

## Inspect nested gauges

`spatial.unrouted_parcels` and `spatial.unused_outlets` warn of gaps between the modeled parcels and the declared outlets. The parcel loader already verifies downstream outlet membership. The annual evaluator independently compares the physical wetland designs with the recorded source and gauge links requiring separate upstream state. A missing or extra link stops the evaluation. A downstream wetland must leave the upstream gauge's treatment multipliers unchanged. Later local treatments can still affect that gauge.

Run the targeted regression tests with `python -m pytest tests/test_qa_coverage.py tests/test_nested_wetland_delivery.py`.
