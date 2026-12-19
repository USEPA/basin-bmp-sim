# How precise are the program comparisons?

Use the [framework comparison](../science/economics.md) to
answer two questions separately. Which practice avoids more mass under
one payment schedule? How much does a change in payment move that gap?
The second question can have a more precise answer because the same
draws occur on both sides of the price change.

For a new [24-program comparison](../research/workflows.md), inspect
`report/primary_tp.csv` and `report/practice_gaps.csv`. After running and
reconciling the three schedules, estimate a fresh sample size.

```bash
python -m examples.east_fork.tools.ledgers outputs/fivemile_prices --plan TP 10
```

This projects fresh paired blocks for an illustrative Monte Carlo standard
error (MCSE) of 10 kg TP/yr. The historical design reused identical
treatments across prices and has a different workload.

## Run from saved results

For an archived [24-program review](programs.md) or the compact Cost 06a
tables, choose a fresh directory outside the source. The analysis reads
retained outcomes and runs no annual models. A plans-only preview lacks
outcomes.

```bash
python -m examples.east_fork.tools.archive cost-precision archives/programs outputs/precision --tp-mcse 10
python -m examples.east_fork.tools.archive cost-check outputs/precision --kind precision
```

The example requests an MCSE of 10 kg of total phosphorus (TP) per
year. Choose an error small enough for the
decision at hand before collecting a new sample. Omit the target for a
descriptive review. Set `--tn-mcse` and `--tss-mcse` separately in kg/yr
for nitrogen and suspended solids. With at least one target,
`--max-evaluations` checks a proposed limit on new annual evaluations.
The command reports workload even when the estimate exceeds that limit.

For the compact Cost 06a export, replace `archives/programs` with the extracted
folder containing `SHA256SUMS.txt`, `rates.json` and the `review` directory.
Keep the original files intact. This route checks the listed digests,
price schedules, plan coverage, draw identities and block summaries.
Only the full review includes the native study files and records how
the root seed was chosen. The compact route leaves that provenance blank.
Historical estimates describe the original offers. Fresh enrollment
uses `BMPStrategy`, which can select different fields at the same seed.
Keep the two sets of estimates separate. The same completed review
supports the [cost-effectiveness report](cost_report.md).

## Interpret the archived gap and ranking

Start with **primary_tp.csv**. These nine budget comparisons cover three
offer rules and three payments for nutrient management. They use the
[susceptible case](decisions.md#what-changes-across-the-four-cases),
with spatially clustered loads and partial shallow TP susceptibility.
A positive gap means nutrient management (590) avoided more TP than
no-till (329) at the crop source under the same budget. The `change_`
columns measure how far the gap moved from the county schedule after
re-enrollment. A negative change can occur even if 590 is still ahead.

- **contrasts.csv** compares every available practice pair within each
  rule, limit, payment schedule, scientific case and pollutant. Each gap
  is left minus right in annual kg avoided. Only 340 and 329 enter the
  prior-use comparison.
- **block_contrasts.csv** gives each block's gap, its price change and
  both means after omitting that block. The `loo_` columns in the summary
  tables give the extrema across these omissions.
- **rankings.csv** separates the highest sample mean from the fraction
  of draws in which a practice alone leads. The latter has a block MCSE.
  Ties within 1e-9 kg/yr count in a separate share for each tied leader.
  A practice earns `leads_all_pairs` only when every pairwise mean
  favors it under the direction check below. A relative leader can
  still have an adverse effect.
- **seeds.csv** identifies paired cells. Read the three seed columns as
  text to preserve all digits. **plan.json** records the source,
  payments, dimensions, targets and workload. **manifest.json** records
  input, script and output digests. Verification checks the installed
  example inputs and saved result files.

## Count independent blocks

First subtract the avoided masses in the same block, inventory, landscape,
response and implementation draw. For a payment effect, also subtract the
county gap in that same draw. Average within each block. The existing
[replication analysis](../pilot/precision.md) then estimates the MCSE as
`s / sqrt(B)`, where `s` is the sample standard deviation of the B block
means. In the archived eight-block example the 128 draws per program
and case share inputs. Only eight block means enter this standard error.

The descriptive direction check requires an absolute mean greater than
two MCSEs and a consistent sign after omitting each block in turn, using
the same numerical tolerance as the paired analysis. Other comparisons
remain unresolved. A single block cannot estimate precision. With no
measurable spread, the analysis reports the observed MCSE and withholds
a proposed sample size and direction. This occurs by construction when
comparing county payments with themselves. The direction check provides
neither a significance test nor simultaneous confidence across comparisons.

## Plan a separate run

For a target MCSE of e, keep the within-block dimensions fixed and plan
`max(2, ceil((s / e)^2))` **fresh independent blocks**. Use new seeds.
The pilot estimates variance and contributes no blocks to this count.
Inspect `loo_min_fresh_blocks` and `loo_max_fresh_blocks` for sensitivity
to each pilot block. The range is withheld if any omission leaves fewer
than two blocks or negligible spread. Recheck achieved MCSE on the new
results. Meeting a target cannot guarantee a clear ranking or validate
the assumed prices.

With two inventories, landscapes, parameter draws and replicates each,
one block contains 16 draws per program and scientific case.

| Scope | Annual evaluations per block |
|---|---:|
| One pair, one case, one payment and one rule, for planning only | 32 |
| All 24 county programs across four cases | 1,536 |
| Historical comparison with verified reuse of unchanged plans | Up to 1,920 |
| Current comparison running all three schedules independently | 4,608 |

The archived `plan.json` workload applies to the historical comparison. Only three
budget-limited 590 programs per alternative schedule can require additional
annual evaluations. Identical physical treatments reuse outcomes. A call
returns all three pollutants together. The counts exclude any separate
work to create an upstream decision review.

The two shared plans take the **maximum** required block count over the
nine primary gaps or all 36 corresponding TP gaps across the four cases.
They use the same draws for every contrast. Both plans concern the gaps
themselves. Read `change_fresh_blocks` separately for the price effects.
A blank requirement in any included row leaves the shared size unknown.
