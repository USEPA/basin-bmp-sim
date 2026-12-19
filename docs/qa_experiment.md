# Are the strategies comparable?

Read `qa.experiment` in each stream's `summary.json` for the physical spending,
sampling checks and design fingerprints. Study reports collect the comparisons in
`report/qa_report.json`. These checks use the full grid even when the run keeps
only summary statistics. They draw no random numbers.

## Pairing and coverage

For every inventory, the framework verifies the physical ID and seed, consistency
of the inventory digest across evaluations, and the order and completeness of
the parameter sets and conditional replicates. It verifies actual selected IDs
and counts against the run plan before publishing the summary.

The comparison uses the alphabetically first strategy as a reference for each
other strategy within the same study. It reports differences in the following
quantities.

| Evidence | Interpretation |
|---|---|
| Selected IDs, grid dimensions, metric declarations, landscape | Check whether both strategies cover the same population, outputs and experimental design. |
| Configured outer distributions, realized outer values, evaluation seeds | Check which scientific streams were shared. |
| Reported paired baselines | Check equality of the actual pre-treatment outputs at each coordinate, including every location. |
| Physical seeds and inventory content | Distinct placement strategies can legitimately differ here. These differences alone do not trigger a warning. |

The fingerprints compare exact values. A warning warrants inspection for
intentional changes, including scientific sources that vary across evaluations.
A match establishes equality only for the recorded evidence. In particular,
equal outlet totals can conceal different parcel loading patterns, and an
external evaluator may ignore a supplied seed. Baseline comparisons require
paired metrics. A legacy stream without these fingerprints is marked
unavailable.

## Distribution and placement checks

The following screens are descriptive. Their thresholds are review defaults.
They never stop an experiment on the basis of a statistical discrepancy.

- **Outer draws.** Each parameter set must contain all declared variables.
  Uniform and discrete draws must be within support, seed draws must be valid
  unsigned 64-bit integers, and crossed levels must reuse the same ordered
  draws of all other factors. The effective sample size `n` is the number of
  draws in one crossed block. Reusing a draw across sites, strategies or
  replicates does not increase this count.
- **Marginal distributions.** Compare empirical cumulative frequencies with
  the specified normal, uniform or equiprobable discrete distribution. Warn
  when the largest absolute difference exceeds `2 / sqrt(n)`. Also flag a
  constant continuous draw when `n > 1`, a constant discrete draw when
  `n >= 12`, and duplicate seeds within one block. With fewer than 20 draws,
  small marginal discrepancies are informational. A concentration of values
  near a bound can signal unintended clipping. This screen cannot identify the
  cause of a discrepancy or inspect unreported draws inside an evaluator.
- **Correlation.** For at least 20 draws, inspect the largest absolute Pearson
  correlation among varying numeric parameters declared independent. Warn
  above `4 / sqrt(n)`. Exclude categorical crossed levels and random seeds.
- **Selection.** Count unused positive-weight sites and site/practice pairs.
  Distinguish a feature from its host parcel. Generated placements must agree
  with eligibility, positive weights, placement limits and stopping reasons.
  For uncapped generation, compare first placements to the site-first design.
  A site's probability is its normalized active weight. A practice's probability
  is the sum over sites of site probability times its conditional probability
  among the site's eligible practices. Warn above five binomial standard
  deviations when expected counts for both selection and nonselection reach
  five. The screen excludes later placements because earlier choices change the
  selection pool. A cap can censor the first draw and saved inventories may be
  a selected subset, so these cases receive coverage counts only.

Multiple screens can flag chance deviations. Investigate unusual patterns across
[independent replications](independent_replications.md) before interpreting a warning as
evidence of a systematic sampling problem.

## Spending

The generation cap stops installation at the first unaffordable placement.
The separate analysis threshold assesses affordability after generation.
A newly generated inventory above its cap blocks publication. A saved
inventory above its historical cap prompts review.

The report counts each physical inventory once, including empty inventories.
Inspect mean realized spending, mean unused budget, utilization, zero-placement
count and stop reasons. A zero cap has undefined utilization. Any unknown
inventory cost leaves the full-population spending mean and its comparison
undefined.

For instance, two strategies under a common $100,000 cap may spend $80,000
and $97,000 on average. The $17,000 spread exceeds the screening threshold of
5% of the common cap. Interpret that comparison as performance under a common
limit. Equal spending would require an additional design constraint. Check the
price year, service lives, discounting and annualization separately before
comparing costs in dollars.

## Persistent landscapes and truncation

With an explicit `landscape_seed`, each annual formulation fingerprints the
ordered parcel, pollutant and pathway labels and their realized background
rates **before** manure and direct livestock additions. The comparison runs
even with diagnostics off. A different fingerprint for the same seed within
one stream stops publication. A mismatch or missing counterpart across
strategies prompts review. This distinguishes a change in spatial loading from
a change in animal sources that happens to alter the same outlet total.
The evidence uses one fingerprint per landscape seed and excludes unseeded
maps. A single occurrence only establishes a reference.

The built-in truncated-normal sampler also reports `sampling.truncation`
when the bounds exclude more than 25% of the parent probability. The count
covers flagged sampling calls, including cost and scientific draws through
that sampler. It excludes deterministic values. The probability is calculated
from the stated normal distribution and limits, independently of the number
of proposals or RNG calls. Review whether the intended mean and spread
describe the original normal or the bounded population. The 25% threshold
is an advisory screening choice. No bounds or sampled values are changed.
