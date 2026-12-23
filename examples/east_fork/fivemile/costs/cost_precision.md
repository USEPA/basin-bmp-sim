# How precise are the program comparisons?

A price increase can clearly reduce a practice's advantage even when
the winner remains uncertain. Matching the same fields and scientific
draws where possible helps isolate the effect of price.

Run the [24-program comparison](programs.md) using the
[framework commands](../../science/economics.md). The enrollment preview
alone gives no uncertainty estimate for avoided mass.

## Interpret the gap and ranking

In `report/primary_tp.csv`, compare three offer rules at three payments
under [partial shallow phosphorus susceptibility](decisions.md#what-changes-across-the-four-cases).
A positive gap favors nutrient management (590) over no-till (329) in
annual crop-source phosphorus avoided. A negative `change_` means 590
lost ground after re-enrollment. It may still lead.

Other files in `report/` explain the result.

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
deviation of the B block means. The full grid gives 32 draws per program
and case. Two block means leave one degree of freedom.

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

For block standard deviation `s` and desired MCSE `e`, plan
`max(2, ceil((s / e)^2))` new independent blocks with fresh seeds.
Keep the same draws per block. Blank `fresh_blocks` means too little
observed spread to project. Two pilot blocks give a noisy estimate of
variance, so check the achieved error on the new run.

`pair_evaluations` counts only the selected pair at one price and case.
The full design crosses two inventories, maps, response profiles and
replicates, giving 16 evaluations per program and case per block.
Each returns three pollutants.

| Full design | Annual model calls per block |
|---|---:|
| One pair, one case, one payment and one rule | 32 |
| All 24 county programs across four cases | 1,536 |
| Three payments with [shared results](programs.md#shared-annual-results) | 1,920 |
| Three payments with `--independent-prices` | 4,608 |

For multiple comparisons check missing projections and use the largest
required block count. Smaller simulation error cannot validate prices.
