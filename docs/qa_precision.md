# How precise is the strategy comparison?

Decide how much Monte Carlo error you can tolerate **before running the experiment**.
For example, if two strategies differ in the probability of attaining a target by
three percentage points, an estimated standard error of four points merits a
larger experiment before using the ranking. The precision check measures how
repeatable the model estimate is under the specified assumptions. Model validity
and the practical importance of a difference require separate evidence.

## Set the limits

The following illustrative settings use the [two-parcel recharge study](../examples/independent/replicated_study.yaml).
In a copy of its study YAML, replace the `independent_replications` section with
the following block. The numbers illustrate the units. Choose limits appropriate
to the decision and the cost of running the model.

```yaml
independent_replications:
  count: 20
  comparisons:
    - left: up_to_two
      right: up_to_one
  precision:
    minimum_replications: 10
    metric_mcse:
      recharge_volume: 5
    probability_mcse: 0.01
```

All three precision settings are optional.

| Setting | Interpretation |
|---|---|
| `minimum_replications` | Require this many independent repeats before assessing a tolerance. The default of two is the mathematical minimum for estimating sample variance. With few repeats, the estimate can be unstable. |
| `metric_mcse` | Each positive absolute limit applies to that metric's individual means and paired differences, across all locations and available quantities. In this example the limit is 5 m³. |
| `probability_mcse` | A positive fraction up to 1. The example limits error to one percentage point for each decision probability and paired probability difference. |

The runner completes the specified count. An unsatisfied limit triggers a warning.
It never changes the number of simulations or stops early. To increase the count,
run a new study in a fresh directory with the other settings unchanged. Reused
initial replicates are part of the enlarged study and should be counted only once.

## Understand the estimates

Each independent repeat contributes one metric mean or one event fraction.
The event denominator includes every scientific evaluation in that repeat.
Events include individual and simultaneous target attainment, affordability
under `analysis.budget_usd`, and joint attainment and affordability when both
are configured. A generation cap by itself creates no affordability event.

Within each repeat, subtract the right strategy's estimate from the left
strategy's estimate. For a single strategy, use its own estimate. For either
series the Monte Carlo standard error (MCSE) equals the sample standard
deviation across repeats divided by the square root of the repeat count.
The [replication guide](independent_replications.md) explains the seed
schedule, paired design and implications of saved inventory ensembles.

For example, with two independent repeats, target attainment fractions of
30% and 70% for A and 20% and 40% for B give paired differences of 10 and
30 percentage points. The mean difference is 20 points and the MCSE is
10 points. Copying the same inner evaluations 50 times leaves this MCSE
unchanged.

### Unknown costs

A target hit with an unknown cost might or might not be affordable. The
lower estimate counts confirmed joint successes. The upper estimate adds
potential successes with unknown cost. Environmental failures remain
failures regardless of cost. For a paired difference the bounds are

- Lower difference = left lower − right upper.
- Upper difference = left upper − right lower.

The report estimates a separate MCSE for each endpoint across repeats.
The gap between endpoints reflects missing cost information. More
replications alone cannot resolve missing costs. When every outcome is
known, the report gives one point estimate. The interval from unknown
costs is distinct from a statistical confidence interval.

## Interpret the assessment

After running `basin-bmp-report` on the parent study, open
`report/qa_report.json` and inspect `precision.estimates` and
`precision.findings`. The calculations use verified whole-study summaries
at every retention level.

Each precision estimate includes its strategy names, quantity or event,
unit, estimate, sample standard deviation, MCSE, tolerance, status and
reason. Decision rows identify the event, target if applicable and
`point`, `lower` or `upper` bound. They also retain the fractions or
differences for each replication.

| Status | Meaning |
|---|---|
| PASS | An estimated nonzero MCSE meets the stated limit and the minimum repeat count is satisfied. |
| WARNING | The repeat count is too low, the observed spread is zero, or the MCSE exceeds the limit. A single repeat leaves the standard deviation and MCSE undefined. |
| INFO | There is variation but no tolerance for this quantity. |

A zero spread can arise from a deliberately fixed baseline, identical
strategies or a rare event missing from every sample. Check that the
intended inputs vary. Unknown costs and a requested probability limit
without a defined event receive separate warnings. Passing endpoint
precision checks can coexist with a wide unknown-cost interval.
