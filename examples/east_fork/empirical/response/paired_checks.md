# Does the shallow phosphorus response change the comparison?

Moving only the cover crop shallow TP interval down by 0.10 changes
the sample ordering on matched land. Under a common spending limit,
nutrient management already leads on TP in these draws. The cover crop
program then meets both illustrative targets less often. The conclusions
are sensitive to assumptions about treatment. EF-08 uses two independent blocks
and EF-10 uses eight. Close gaps require additional independent replication.

## Comparison at the original seeds

The [draw table](paired_draws.csv) reports avoided kg/yr for cover crops
(340) and nutrient management (590). Each row pairs the same block,
inventory index, parameter set, replicate and evaluation seed at outlet 1.
The inventory hash is for 340. Import seeds and hashes as text. All 160
paired 340 evaluations retained the same field order, inventory hash,
cost, TN and TSS, with numerical checks at 1e-7 kg/yr or USD. Each had a
smaller TP reduction. The 590 results also matched across response cases.

| Study | TP avoided by 340, reference → weak | TP avoided by 590 | Difference 340 − 590, reference → weak | Paired shift in 340 |
|---|---:|---:|---:|---:|
| EF-08, matched land | 140.21 → 113.27 | 139.32 | +0.89 → −26.04 | −26.94 (5.59) |
| EF-10, $87,990 per program | 121.07 → 97.90 | 380.94 | −259.88 → −283.05 | −23.17 (2.10) |

Units are kg TP/yr. Parentheses give the Monte Carlo standard error
(MCSE) of the shift. EF-08 varies loading, pathways and shallow
susceptibility in case L1P1E1. Uniform selection with separate payment
caps enrolls the same fields for each practice. On that land the
reference gap has MCSE 11.69 and the weak gap 6.11. Different signs for
the two reference blocks account for the small reference mean. EF-10
uses uniform offers and the $25.22/acre nutrient management alternative.
Its $65.91/acre cover crop payment buys less land, so the gap also
reflects different treatment acreage. EF-10 uses clustered loads.
Do not attribute all differences between studies to cost.

The [existing precision criteria](../../fivemile/attainment/precision.csv)
use 10 kg TP/yr as an illustrative meaningful difference. The shift in
EF-08 exceeds that amount in both blocks. Its MCSE exceeds the
2.5 kg/yr numerical goal. In EF-10 the shift exceeds 10 kg/yr in
8 of 8 blocks.
Its MCSE meets the 2.5 kg/yr numerical goal. Neither
check establishes a locally supported practice ranking.

## Joint targets

Count a hit when the same evaluation avoids at least 2,000 kg TN and
100 kg TP per year. The separate test on conditional means averages
annual mass over repetitions within inventory and parameter set before
testing the pair. These calculations exclude the EF-08 sediment target.

| Study | 340 individual hits, reference → weak | 340 conditional mean hits | 590 individual hits | 590 conditional mean hits |
|---|---:|---:|---:|---:|
| EF-08 | 26/32 → 21/32 | 13/16 → 10/16 | 25/32 | 14/16 |
| EF-10 | 73/128 → 45/128 | 19/32 → 11/32 | 128/128 | 32/32 |

[Block results](paired_blocks.csv) contain the TP quantities in kg/yr
and joint frequencies as fractions. Columns starting with `mean_joint`
use the conditional means. Subtract within block before averaging and
divide the sample standard deviation of the paired shifts by the
square root of the block count for their MCSE. The 340 individual hit
rate falls by 15.63 percentage points (MCSE 3.13) and
21.88 points (MCSE 4.26), respectively. The 2-point precision goal
is missed in both samples. Zero observed spread in an indicator
cannot establish certainty. These are simulation checks,
with no estimate of annual regulatory attainment.

## Reproduce these contrasts

Use the installed `basin-bmp-run <study> <output>` and
`basin-bmp-report <output>` commands from the repository root. Use
a fresh output directory per row. Each study keeps the original seeds,
prices and budget rules. The study files point directly to their inputs.

| Comparison | Study | Evaluations |
|---|---|---:|
| EF-08 reference | [L1P1E1](../../fivemile/factorial/study_L1P1E1.yaml) | 96 |
| EF-08 weaker shallow TP | [Matched fields](../cases/matched_weak.yaml) | 96 |
| EF-10 reference | [Uniform offers](../../fivemile/attainment/study_uniform.yaml) | 256 reused from 640 |
| EF-10 weaker shallow TP | [Uniform offers](../cases/block_weak.yaml) | 256 |

The [factorial design](../../fivemile/factorial/readme.md) uses two
blocks with three strategies, two inventories per strategy, four parameter
sets and two repetitions. Report the 340 and 590 contrast for L1P1E1.
The [attainment comparison](../../fivemile/attainment/readme.md) uses
all eight uniform-offer blocks, one inventory per strategy, four
parameter sets and four repetitions. Reuse `uniform_340` and
`uniform_590_2522` from its five programs. Only the weak case needs a
separate run once the reference is available. The contrast covers
one factorial combination, one offer rule and one pair of prices.

1. Within each `replications/<block>/runs/<strategy>/stream.sqlite`,
   read `inventories` and `evaluations`. Verify the ordered parcel IDs,
   placement costs and seeds for each reference and weak response pair.
   For EF-08 also check the same field order across all three practices.
2. Negate `values.<pollutant>_export.1.change` for avoided mass.
   The standard report's 340 minus 590 **change** has the opposite sign
   from the 340 minus 590 **avoided mass** shown here. Match weak and
   reference on each row before summarizing by block.
3. The [draw table](paired_draws.csv) holds one paired record per
   comparison key. Check the inventory hash for 340, evaluation seed
   and signed mass before averaging. Do not count the same uniform
   reference again in the price analysis. See [archive provenance](../readme.md#reproduce-the-archived-comparisons)
   for the two external source archives.
