# How stable is the pilot comparison?

The [pilot](readme.md) compares 24 strategies across eight studies.
Use it to measure how plan choices change the outcome. **128 stochastic
evaluations per strategy share only eight plans, four load maps and two
response settings.** Close rankings and rare outcomes remain uncertain.

| Study | Inventories per strategy | Shared parameter sets | Replicates per combination | Evaluations per strategy |
|---|---:|---:|---:|---:|
| Fixed | 8 | 1 | 1 | 8 |
| Persistent loads | 8 | 4 maps | 1 | 32 |
| Stochastic | 8 | 4 maps × 2 response settings | 2 | 128 |
| Each of five pathway and spatial sensitivity studies | 8 | 4 maps | 1 | 32 |

Compare uniform rates with the fixed result for the same inventory.
With variable rates, pair each pathway case to the same independent-rate
map. Spatial sharing can change regional mass even at a common seed.
Compare alternatives within cases first. Diagnostic replays and repeated
fixed results add no independent maps.

Each evaluation returns three pollutants. In the stochastic study, a plan
appears 16 times, a map 32 times and a response setting 64 times per strategy.

## D25 and D31 · Variation in the simulated outcomes

In `fixed`, only the plan varies. In `loads`, field rates also vary by
map. In `stochastic`, each cell holds one plan, map and response profile
(including failure probability) fixed while placement outcomes vary.
Switching maps also changes event seeds. Use `loads` to isolate map effects.

In `variance.csv`, the [framework](../../../../docs/uncertainty_analysis.md#summaries-and-finite-grid-variance-partition)
provides four components. For each one, average the squared deviations
below for one strategy, study and pollutant.
G denotes the grand mean, I and P the inventory and parameter means,
C the cell mean and Y the replicate result.

| Component | Deviation | Question |
|---|---|---|
| Inventory | I − G | Which plans have higher or lower average benefits across shared assumptions? |
| Shared parameters | P − G | Which shared assumptions shift average benefits across plans? |
| Interaction | C − I − P + G | Does a shared assumption affect some plans more than others? |
| Within combination | Y − C | How much do results vary when the plan and shared assumptions stay fixed? |

The components sum to population variance on this equally weighted grid.
Changing the sign preserves variance. A single level cannot reveal variation
along an axis. Shares are undefined at zero variance.

For multiple maps, `crossed_variance.csv` [splits](../../../../docs/crossed_factor_analysis.md)
shared parameters into map, response and their interaction. It splits
inventory × parameters likewise. Inventory and within-cell variance bring
the total to eight terms. With two repeats, noise in cell means can inflate
the apparent effects and interactions.

To measure **placement spread at a given map**, average each inventory’s
results over responses and repeats. Take the population variance across
inventories, average over maps and take the square root. The result is
`rms_within_factor_inventory_sd` (kg/yr). Its square already equals inventory
plus inventory × map variance.

## D26 and D27 · Paired differences and precision

In `evaluations.csv`, pair strategies by study, pollutant, inventory,
parameter set and replicate. The pilot checks seeds and baseline masses.
Matched plans use the same fields. Budget plans can differ by price.

Across `loads` and `stochastic`, match by strategy, inventory and
`landscape_id`. One load-only result can match multiple stochastic
outcomes with different parameter IDs. Zero denotes uniform rates for maps
or nominal effects for responses. With one map, `crossed_variance.csv`
contains only its header.

In `paired.csv`, **positive favors the left alternative**. Subtract right
avoided mass from left before averaging. The 5th and 95th percentiles in
this file and `summary.csv` describe outcomes. They cannot bound error
in the mean.

Count each evaluation reaching the threshold for individual attainment.
For a conditional mean, first average event repeats for a given plan, map
and response profile. Neither measure estimates weather-year success.

### Plan a precision check

For Monte Carlo error, choose a tolerance in kg/yr or percentage points.
Repeat the entire design with independent seeds and fresh directories,
preserving within-run pairings. Use one signed contrast per run. Its mean
has standard error equal to the sample standard deviation divided by √B
for B independent runs. Identical estimates alone cannot establish precision.

The [decision studies](../../science/decision_metrics.md) supply independent
blocks. In the [24-program comparison](../../research/workflows.md), pool
inventory-specific runs **within** each block before estimating variance.
Check components against population variance and placement spread against
the retained draws.

Increase `--inventories` for plan selection, `--landscapes` for field
patterns or `--parameters` for shared effects and failure probabilities.
Use `--replicates` to stabilize placement outcomes at fixed settings.
The [two-axis bootstrap](../../research/monte_carlo.md) describes a different design.
Resampling each map and response combination independently would lose the
pairing across maps.

## Matched-land phosphorus check

This calculation applies to the **[four decision cases](../costs/decisions.md#what-changes-across-the-four-cases)**,
which all include failures. The pilot’s `fixed` and `loads` cases have no
failures. Use a multiplier of 1 there.

Condition on the same enrolled fields, one practice per field and unit
delivery. Enrollment precedes drawing the map. With independent scientific
factors, **expected** annual phosphorus avoided per hectare equals the product of

1. [Mean loading](../../tools/delivery.py) of 1.3 kg TP/ha/yr.
2. Expected performance of 1 − 0.15 × (1 − 0.25) = 0.8875. Average failure
   probability is 15% and a failure retains one-quarter of the effect.
3. Mean efficiency from `efficiency_stochastic.csv`, weighted by 30% surface,
   40% shallow and 30% deep mass. Only shallow 590 uses susceptibility s.

| Practice | Surface | Shallow | Deep | Weighted fraction before failures |
|---|---:|---:|---:|---:|
| No-till (329) | 0.50 | −0.05 | 0.02 | 0.136 |
| Cover crops (340) | 0.40 | 0.10 | 0.05 | 0.175 |
| Nutrient management (590) | 0.40 | 0.25 × s | 0.15 | 0.165 + 0.10 × s |

Use s = 1 for `stochastic`, `combined` and `clustered`, then s = 0.5 for
`susceptible`. The 590 coefficient falls from 0.265 to 0.215, costing
1.3 × 0.8875 × 0.05 = **0.05769 kg TP/ha/yr**. Its expected advantage
over 329 remains **0.09115 kg TP/ha/yr**. Multiply by mean matched hectares
in `scores.csv` to compare magnitudes with `precision.csv`. Reverse the
sign for 329 minus 590.

At reference deep response, 590 still exceeds 329 at s = 0 and ties
340 at s = 0.10. Changing pathway spread or sharing rates can alter
individual winners while preserving these expectations. The arithmetic
requires [credible susceptibility](../../practices/field_evidence.md)
for local use. Multiple treatments, varying delivery or dependent factors
require a different calculation. For differing areas under a common budget,
see [deep response](../deep.md).
