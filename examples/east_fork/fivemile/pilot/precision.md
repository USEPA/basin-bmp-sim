# How stable is the pilot comparison?

The [pilot](readme.md) runs eight program studies on the same 24 strategies. The
default design demonstrates pairing and interpretation. It is too small
to resolve close rankings or estimate rare-event probabilities reliably.

| Study | Inventories per strategy | Shared parameter sets | Replicates per combination | Evaluations per strategy |
|---|---:|---:|---:|---:|
| Fixed | 8 | 1 | 1 | 8 |
| Persistent loads | 8 | 4 maps | 1 | 32 |
| Stochastic | 8 | 4 maps × 2 response settings | 2 | 128 |
| Each of five pathway and spatial sensitivity studies | 8 | 4 maps | 1 | 32 |

For pathway variation at uniform rates, pair each result with the single
fixed outcome for that inventory. Reusing that outcome adds no independent
information. For variable rates, use the same map identifier across the
independent-rate and pathway cases. Spatial sharing changes the source
draws. A seed pairs the experimental inputs but cannot ensure equal regional
mass across sharing rules. Compare within-case paired differences first.
Do not pool these cases or include the diagnostic replays as extra maps.

Each evaluation supplies three pollutants. In the stochastic study each
plan appears 16 times, each map 32 times and each response setting 64
times per strategy. The 128 results share these inputs.

## D25 and D31 · Variation in the simulated outcomes

In `fixed`, only the enrolled fields vary within a strategy. Use `loads`
to see how plan differences change across maps with the same practice
effects and no failures. In `stochastic`, a cell combines one inventory,
one map and one response setting. Replicates vary placement outcomes
while keeping field rates, effects and failure probability fixed. Changing
maps also changes the event seed. Use `loads` to isolate field differences
from event noise.

Use the framework's [finite-grid variance partition](../../../../docs/uncertainty_analysis.md#summaries-and-finite-grid-variance-partition)
in `variance.csv` for a single strategy, case and pollutant. Let G denote
the grand mean, I and P the inventory and parameter marginal means, C the
cell mean, and Y the replicate result. Each component is the average
squared deviation shown below.

| Component | Deviation | Question |
|---|---|---|
| Inventory | I − G | Which plans have higher or lower average benefits across shared assumptions? |
| Shared parameters | P − G | Which shared assumptions shift average benefits across plans? |
| Interaction | C − I − P + G | Does a shared assumption affect some plans more than others? |
| Within combination | Y − C | How much do results vary when the plan and shared assumptions stay fixed? |

The components add to the population variance of the complete, equally
weighted grid. Reversing the sign of export change to report avoided mass
preserves variance. Shares are undefined for a constant result. An axis
represented by one level cannot reveal variability along that axis.

For runs with multiple maps, `crossed_variance.csv` gives the framework's
[finer partition](../../../../docs/crossed_factor_analysis.md) of that same
variance. Split shared parameters into map, response setting and their
interaction. Split their interaction with inventory the same way. Together
with inventory and within-cell variance, these give eight components.
The response setting combines practice effects and the failure probability.
With two replicates, sampling noise in cell means can inflate the observed
interaction and marginal variation.

**How much does placement matter on a given map?** Average outcomes for
each inventory on that map over response settings and replicates. Compute
the population variance among inventory averages. The square root of
the mean of these variances over maps is `rms_within_factor_inventory_sd`
in kg/yr. Its square equals the sum of inventory and inventory × map
variance. Adding it again would double count placement.

## D26 and D27 · Paired differences and precision

Use `evaluations.csv` to inspect baseline and treated mass. Within a study
and pollutant, pair alternatives at the same inventory, parameter-set and
replicate IDs. The pilot checks that evaluation seeds and starting loads
agree. The matched-land comparison also holds enrolled units fixed across
practices. Under the public cap, different prices can change those units.

Across `loads` and `stochastic`, match plans by strategy and inventory,
then align `landscape_id`. One load-only result has several stochastic
counterparts. Their parameter-set IDs can differ. Map zero marks uniform
rates, and response zero marks nominal effects. A run with one sampled
map cannot estimate differences across maps and leaves
`crossed_variance.csv` with its header only.

In `paired.csv` the difference is the left alternative's avoided mass
minus the right alternative's. A positive value favors the left alternative.
Subtract before summarizing. An identical shift of 100 kg/yr in both
alternatives cancels from the difference. The 5th and 95th percentiles in
`paired.csv` and `summary.csv` describe the simulated outcomes. They do
not bound the error in the estimated mean.

Attainment counts individual evaluations at or above each illustrative
threshold. All hits or all misses in this small grid leave the tails
uncertain. For a long-term target, first average over transient events
for a fixed plan and landscape. Estimating the frequency of successful
weather years would require an additional experiment.

### Plan a precision check

The [four decision cases](../../science/decision_metrics.md) use independent
replication blocks. In the [24-program comparison](../../research/workflows.md),
pool the inventory-specific runs inside each block before estimating
variance. The paired analysis checks the framework variance components
against the observed population variance and checks the within-map plan
spread against the retained draws.

The default run reports descriptive results. To assess Monte Carlo error
for a particular decision, choose a tolerance in kg/yr or percentage
points in advance. Repeat the entire experiment in fresh directories with
different independent seeds, keeping the same design and all within-run
pairings. Use the same signed contrast in every run. For B independent
repeats, the standard error of their mean is the sample standard deviation
of the B contrast estimates divided by √B. Identical estimates alone
cannot establish negligible uncertainty.

Increase `--inventories` for plan selection, `--landscapes` for field
patterns or `--parameters` for shared effects and failure probabilities.
Use `--replicates` to stabilize placement outcomes at fixed settings.
The [two-axis bootstrap](../../research/monte_carlo.md) describes a different design.
Resampling each map and response combination independently would lose the
pairing across maps.

## Matched-land phosphorus check

For this crop-only experiment, there is a useful check on the direction
and size of a simulated difference. Condition on the **actual enrolled
area** and average over new scientific and implementation draws. The
paired practices cover the same fields, with a single treatment per
field and unit delivery. The design does not use the simulated load
map to admit fields. Under those assumptions the expected TP reduction
per enrolled hectare is the product of three quantities.

1. The [scaled input curve](../../tools/delivery.py)
   has a mean of 1.3 kg TP/ha/yr.
2. Failure probability averages 0.15. A failed placement retains one
   quarter of its signed effect. The expected multiplier is
   1 − 0.15 × (1 − 0.25) = 0.8875.
3. Weight each signed mean in the saved `efficiency_stochastic.csv`
   by its mean share of TP. The shares are 0.30 surface, 0.40 shallow
   and 0.30 deep. In the last case, multiply only the 590 shallow
   coefficient by the mean susceptible fraction, s.

| Practice | Surface | Shallow | Deep | Weighted fraction before failures |
|---|---:|---:|---:|---:|
| No-till (329) | 0.50 | −0.05 | 0.02 | 0.136 |
| Cover crops (340) | 0.40 | 0.10 | 0.05 | 0.175 |
| Nutrient management (590) | 0.40 | 0.25 × s | 0.15 | 0.165 + 0.10 × s |

The first three cases use s = 1. The final case has s = 0.50, giving
590 a weighted fraction of 0.215. The assumed loss of benefit is
1.3 × 0.8875 × (0.265 − 0.215) = **0.05769 kg TP/ha/yr**.
The expected 590 advantage over 329 remains about **0.09115 kg TP/ha/yr**.
Multiply by the mean enrolled hectares from the matched rows in
`scores.csv` to compare with the absolute differences in `precision.csv`.
The no-till minus nutrient management contrast has the opposite sign.

With the reference deep response, even if no shallow TP responds,
590's weighted fraction of 0.165
exceeds 329's 0.136. Cover crops and nutrient management have the same
expected effect at s = 0.10. These comparisons follow from the assumed
coefficients and independent sampling of rates, pathway fractions,
susceptibility, response and failure. Under this design, changing pathway
variability or sharing rates among neighbors can change the spread and
the winning practice on a given draw while preserving expected benefits.

This arithmetic checks the [paired experiment](../../science/decision_metrics.md).
All reported simulations come from the annual evaluator. Distinct
prices under a common budget change enrolled hectares. Dependence
between loading and treatment, multiple practices, varying delivery or
site-specific effects would require a different check. The assumed
susceptibility still needs [local evidence](../../practices/field_evidence.md).

For the expected deep response under a common **budget**, see the
[paired bound](../deep.md).
