# How stable is the phosphorus ranking?

The [introductory price test](../fivemile/readme.md) changes the apparent
winner at a fixed $87,990 spending cap. The two programs still split the
16 paired evaluations evenly at either schedule. Two enrolled plans per
program do not resolve which practice usually performs better.

The [EF-10 experiment](../../fivemile/attainment/readme.md) tests three
specified nutrient management payments. It uses independent blocks and
different seeds from the introduction. The historical ratio of $31.9856/ac
falls between two of its prices. Because fields enter or leave as whole
units, we have kept the tested prices and avoided interpolating an
outcome at the historical rate.

## Uniform offers

| 590 payment ($/ac) | TP avoided by 590 minus 329 (kg/yr) | Monte Carlo SE | Approximate 95% interval | Change in 590 benefit from $25.22 |
|---:|---:|---:|---:|---:|
| 25.22 | +73.78 | 40.55 | −22.11 to +169.67 | Reference |
| 28.64 | +29.31 | 34.55 | −52.39 to +111.00 | −44.47 |
| 33.14 | −25.42 | 31.98 | −101.05 to +50.20 | −99.20 |

Increasing the assumed price reduces the amount of land that can enroll.
All three selection rules show a lower mean benefit for 590 at higher
payments. The paired change within 590 is more precise than the
cross-practice ranking. For uniform selection at $33.14 the estimated
price effect is −99.20 kg/yr with an approximate interval of −124.99 to
−73.41. Each comparison with no-till still admits either ordering.

## Rebuild the checks

The [block table](price_blocks.csv) and [summary](price_precision.csv) use
the 1,920 EF-10 evaluations identified by external archive
[R10](../readme.md#reproduce-the-archived-comparisons).
They are a reanalysis of existing simulations. To regenerate, run the
three original EF-10 selection rules. Match strategies by selection rule,
block, parameter set and replicate. Check the evaluation seed at each key.
The four parameter sets and four replicates have one plan per strategy
in a block. Use the original rule-specific eligibility and payments.

- Negate annual change to obtain avoided kg/yr. Take 590 minus no-till
  at each key. For the price effect, instead subtract the 590 benefit
  at $25.22/ac. Average each difference within its block.
- For joint attainment, first test each evaluation against both 2,000 kg TN
  and 100 kg TP avoided, then difference indicators and average. This is the
  single-evaluation measure. The [response analysis](../response/paired_checks.md)
  separately checks the average across conditional repeats.
- Use eight equally weighted block means. Monte Carlo SE is their sample
  standard deviation divided by the square root of eight. The approximate
  interval adds and subtracts 2.364624 × SE with seven degrees of freedom.
  It describes simulation precision conditional on these settings. With
  eight blocks the distributional assumption is difficult to assess.
  These intervals are pointwise and carry no adjustment for multiple tests.
- Compare with the [existing precision criteria](../../fivemile/attainment/precision.csv).
  The illustrative meaningful difference is 10 kg TP/yr. The SE goals are
  2.5 kg TP/yr or 0.02 in joint probability. None of the nine comparisons
  meets either goal. The two objectives can lead to different choices.

The [two-program reruns](../response/paired_checks.md) reuse EF-10 uniform
blocks. Do not combine their evidence with the original blocks as if
they were independent samples. New trials, verified eligibility and
field data are needed to establish local predictive accuracy.

## What changes with a watershed budget?

Rerun the [existing analysis at $700,000](../../watershed/analysis_700k.yaml)
after the [historical full-parcel study](../../watershed/study_combined.yaml).
These comparisons use the original loading curves. Keep them separate
from the [cultivated-area study](../../watershed/study_cultivated.yaml). The [two budget checks](budget.csv)
use the same 72 evaluations. For the 300-placement mixed strategy,
19 of 24 evaluations meet both nutrient targets at either cap. Zero
also fit $600,000. At $700,000 two of three plans fit and 12 evaluations
meet both the budget and the nutrient targets. The 300-placement
cover crop program meets both nutrient targets on all 24 evaluations
and exceeds both budgets every time. The 100-placement mixed program
fits both budgets and misses the paired target in all 24 evaluations.
This is a whole-plan affordability check, separate from the Fivemile
payment test where a changed price determines who enrolls.
