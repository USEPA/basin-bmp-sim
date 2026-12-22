# Regional treatment and missing sources

Use the [L2 study](readme.md#start-with-l2) once. The three regional
animal sources have disjoint receivers, unit delivery and no shared
capacity or budget. Both practices are applied in every region under
`combined`. The same treatment can be assigned to a subset by summing
the corresponding regional effects. This shortcut ceases to work if
one region can affect treatment, manure allocation or delivery in another.

## Treatment coverage

In the L2 decision report, find the `combined` strategy. For each
nutrient, negate `change.mean` under the regional location for a
single-region program (L4). Subtract that benefit from the full benefit
under `total` for a program missing that region (L6). Subtract the L6
benefit from `total.baseline.mean` to get remaining export. All means
refer to the same 16 annual evaluations in kg/yr. Use unrounded values.

| Region | TN avoided there | TP avoided there | TN avoided elsewhere | TP avoided elsewhere | TP remaining if missed |
|---|---:|---:|---:|---:|---:|
| Headwaters | 2,315.60 | 406.37 | 759.90 | 141.00 | 806.11 |
| Cloverlick | 634.25 | 117.95 | 2,441.25 | 429.42 | 517.70 |
| Backbone | 125.65 | 23.05 | 2,949.85 | 524.33 | 422.79 |
| All three | 3,075.50 | 547.38 | 0 | 0 | 947.12 |

About 74% of the modeled TP benefit comes from Headwaters. The regional
stock, possible contributing area and [lot exposure](treatment.md#how-much-does-lot-contact-matter)
drive this result. It does not establish which farm to prioritize.

## Inventory omission

Suppose the program reaches Cloverlick and Backbone. Removing Headwaters
swine from the inventory (L7) subtracts their **untreated** export from
both the starting and remaining loads of this partial program.
Alternatively, sum the two included regions' baselines and their two
treated loads directly from L2. The ratio of mean avoided to mean
baseline TP changes solely because of the denominator.

| Inventory | TP before (kg/yr) | TP remaining (kg/yr) | TP avoided (kg/yr) | Share avoided |
|---|---:|---:|---:|---:|
| All three regions | 947.12 | 806.11 | 141.00 | 14.9% |
| Headwaters swine omitted | 244.04 | 103.03 | 141.00 | 57.8% |

This does not quantify the unlocated cattle record.

The [tests](../tests/test_livestock.py) check these identities with
single-draw native placements for single regions, partial coverage and
zero Headwaters count. These checks replace three standalone studies
totaling 144 evaluations. Derive each paired record before calculating
uncertainty. Marginal percentiles cannot be subtracted to obtain the
percentile of a difference.
