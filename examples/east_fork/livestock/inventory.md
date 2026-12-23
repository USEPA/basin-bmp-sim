# Regional treatment and missing sources

Missing **treatment** changes avoided mass. Missing **inventory** can
change the reported percentage even when the same land receives treatment.
Both comparisons use the [L2 study](readme.md#start-with-l2) once.

## Treatment coverage

Use `combined` (storage plus field management) in the decision report.
The regions have separate receiving land, unit delivery and no shared
capacity or budget. Use the same 16 annual outcomes for total nitrogen
(TN) and total phosphorus (TP).

1. **Treat one region (L4).** Negate its `change.mean` to get kg/yr avoided.
2. **Skip it (L6).** Subtract that benefit from the benefit at `total`.
3. **Find remaining export.** Subtract the L6 benefit from `total.baseline.mean`.

Use unrounded values. These identities require independent routing and
allocation across regions.

| Region | TN avoided there | TP avoided there | TN avoided elsewhere | TP avoided elsewhere | TP remaining if missed |
|---|---:|---:|---:|---:|---:|
| Headwaters | 2,315.60 | 406.37 | 759.90 | 141.00 | 806.11 |
| Cloverlick | 634.25 | 117.95 | 2,441.25 | 429.42 | 517.70 |
| Backbone | 125.65 | 23.05 | 2,949.85 | 524.33 | 422.79 |
| All three | 3,075.50 | 547.38 | 0 | 0 | 947.12 |

Headwaters accounts for 74% of modeled TP avoidance. This depends on
regional stock and [lot exposure](treatment.md#how-much-does-lot-contact-matter).
It cannot rank individual farms.

## Inventory omission

Keep treatment in Cloverlick and Backbone. Omitting Headwaters swine (L7)
removes their untreated export from the starting and remaining loads.
The same 141.00 kg/yr avoided now represents a larger share.
Sum the two included regions' baseline and treated exports from L2 to
reproduce the second row.

| Inventory | TP before (kg/yr) | TP remaining (kg/yr) | TP avoided (kg/yr) | Share avoided |
|---|---:|---:|---:|---:|
| All three regions | 947.12 | 806.11 | 141.00 | 14.9% |
| Headwaters swine omitted | 244.04 | 103.03 | 141.00 | 57.8% |

L7 gives no estimate for the unlocated cattle record. For uncertainty,
calculate each paired difference before taking percentiles. The
[tests](../tests/test_livestock.py) check each identity against single
draws with regional placements or zero swine. Reusing L2 saves 144
evaluations across three former studies.
