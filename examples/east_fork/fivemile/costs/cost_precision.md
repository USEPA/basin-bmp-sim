# How precise are the program comparisons?

Use the [framework comparison](../../science/economics.md) to
answer two questions separately. Which practice avoids more mass under
one payment schedule? How much does a change in payment move that gap?
The second question can have a more precise answer because the same
draws occur on both sides of the price change.

Complete the [24-program comparison](programs.md). The enrollment preview
alone cannot estimate the uncertainty of a reduction.

## Interpret the gap and ranking

Start with **primary_tp.csv**. These nine budget comparisons cover three
offer rules and three payments for nutrient management. They use the
[susceptible case](decisions.md#what-changes-across-the-four-cases),
with spatially clustered loads and partial shallow TP susceptibility.
A positive gap means nutrient management (590) avoided more TP than
no-till (329) at the crop source under the same budget. The `change_`
columns measure how far the gap moved from the county schedule after
re-enrollment. A negative change can occur even if 590 is still ahead.

The following files are under `report/`.

- `practice_gaps.csv` gives the avoided mass of the higher practice code
  minus that of the lower code in kg/yr. The `change_` columns compare
  the gap with the county schedule. The `step_` columns compare the gap
  with the previous scientific case at the same price.
- `block_means.csv` retains one average for each practice in each
  independent block. Match the same rule, limit, case, pollutant, price
  and block before subtracting. In the gap table, `loo_min_kg_yr` and
  `loo_max_kg_yr` give the extreme means after omitting one block at a time.
- `cost_effectiveness.csv` separates the highest sample mean from the
  fraction of draws in which a practice alone leads. Ties within 1e-9
  kg/yr count separately. A practice earns `leads_all_pairs` only when
  every pairwise mean favors it under the direction check below.
  A relative leader can still increase export.
- `annual.csv.gz` identifies paired draws. Read seed columns as exact
  integers or text. The [cost guide](cost_report.md) explains how to
  trace each plan to the ledgers and check the report.

## Count independent blocks

First subtract the avoided masses in the same block, inventory, landscape,
response and implementation draw. For a payment effect, also subtract the
county gap in that same draw. Average within each block. The
[replication analysis](../pilot/precision.md) then estimates the Monte Carlo
standard error (MCSE) as `s / sqrt(B)`, where `s` is the sample standard
deviation of the B block means. The full grid has 32 draws per program and case. Only two
block means enter this standard error, leaving one degree of freedom.

The descriptive direction check requires an absolute mean greater than
two MCSEs and a consistent sign after omitting each block in turn, using
the same numerical tolerance as the paired analysis. Other comparisons
remain unresolved. A single block cannot estimate precision. With no
measurable spread, the analysis reports the observed MCSE and withholds
a proposed sample size and direction. This occurs by construction when
comparing county payments with themselves. The direction check provides
neither a significance test nor simultaneous confidence across comparisons.

## Plan a separate run

Choose an acceptable MCSE before collecting a fresh sample. This command
verifies the saved comparison and prints a CSV projection for a target
of 10 kg TP/yr. Substitute `TN` or `TSS` and a positive target in kg/yr
for a different pollutant.

```bash
python -m examples.east_fork.tools.ledgers outputs/programs --plan TP 10 > outputs/tp_sizing.csv
```

For a target MCSE of `e`, keep the within-block dimensions fixed and plan
`max(2, ceil((s / e)^2))` fresh independent blocks. Use new seeds. A
blank `fresh_blocks` value indicates insufficient observed spread for a
projection. The pilot estimates variance and contributes no blocks to
this count. With only two starting blocks the estimated variance can
change substantially on repetition. Check achieved MCSE on the new run.

The `pair_evaluations` column covers the selected pair, case and price.
In the full design two inventories, two landscapes, two parameter draws
and two replicates produce 16 evaluations per program and case per
block. Each evaluation returns all three pollutants.

| Scope | Annual evaluations per block |
|---|---:|
| One pair, one case, one payment and one rule | 32 |
| All 24 county programs across four cases | 1,536 |
| All 24 programs across four cases and three payments | 4,608 |

For a shared run across comparisons, inspect the largest block
requirement and check for missing projections before budgeting the
whole grid. Meeting an error target cannot guarantee a clear ranking
or validate the assumed prices.
