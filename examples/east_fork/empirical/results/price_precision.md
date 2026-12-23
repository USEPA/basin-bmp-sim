# How stable is the phosphorus ranking?

With $87,990 per program, a higher payment for nutrient management (590)
reduces its modeled phosphorus benefit. **The ranking against no-till
(329) remains uncertain.** Each [introductory price test](../fivemile/readme.md)
splits 16 paired outcomes evenly despite a switch in the mean leader.

[EF-10](../../fivemile/attainment/readme.md) uses different seeds and eight
independent blocks. It tests three rates. Whole fields enter or leave
as prices change, so these results cannot be interpolated to the
historical $31.9856/ac ratio.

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

The [historical full-parcel study](../../watershed/study_combined.yaml)
and its [$700,000 analysis](../../watershed/analysis_700k.yaml) reuse
the same 72 evaluations. Raising the cap changes affordability alone.
Fivemile instead changes who enrolls. Keep the [historical budget
checks](budget.csv) separate from the [cultivated study](../../watershed/study_cultivated.yaml).

| Whole-parcel program | Both nutrients | Both and within $600,000 | Both and within $700,000 |
|---|---:|---:|---:|
| Mixed, 100 placements | 0/24 | 0/24 | 0/24 |
| Mixed, 300 placements | 19/24 | 0/24 | 12/24 |
| Cover crops, 300 placements | 24/24 | 0/24 | 0/24 |

All small mixed plans fit either cap. Two of three larger mixed plans fit
the higher cap. Every cover crop plan exceeds both caps.
