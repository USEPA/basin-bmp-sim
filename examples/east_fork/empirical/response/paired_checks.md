# Does the shallow phosphorus response change the comparison?

Reducing cover crop removal of shallow total phosphorus (TP) by
10 percentage points reverses the **sample ranking on matched land**
(EF-08, two blocks). Under equal budgets, nutrient management leads
either way (EF-10, eight blocks). These comparisons test sensitivity.
Small differences need more independent blocks.

## Comparison at the original seeds

Each [draw](paired_draws.csv) pairs cover crops (340) and nutrient
management (590) by block, inventory index, parameter set, repeat and
seed at outlet 1. Read seeds and 340 inventory hashes as text.
All 160 cover crop pairs preserved ordered fields, hash, cost, TN and
TSS (numeric tolerance 1e-7 kg/yr or USD). Each avoided less TP.
All 590 results stayed fixed.

| Study | TP avoided by 340, reference → weak | TP avoided by 590 | Difference 340 − 590, reference → weak | Paired shift in 340 |
|---|---:|---:|---:|---:|
| EF-08, matched land | 140.21 → 113.27 | 139.32 | +0.89 → −26.04 | −26.94 (5.59) |
| EF-10, $87,990 per program | 121.07 → 97.90 | 380.94 | −259.88 → −283.05 | −23.17 (2.10) |

Values are kg TP/yr. Parentheses give Monte Carlo standard errors (MCSE).

- **EF-08** varies loads, pathways and susceptibility in L1P1E1.
  Practice-specific caps buy the same fields. Reference blocks disagree
  on the winner. Gap MCSEs are 11.69 and 6.11 for reference and weak.
- **EF-10** uses clustered loads and uniform offers. At $65.91/acre,
  cover crops reach less land than nutrient management at $25.22/acre.
  The studies also differ in loading, so cost alone cannot explain the gap.

The absolute 340 shift exceeds the [illustrative 10 kg/yr criterion](../../fivemile/attainment/precision.csv)
in both EF-08 blocks and all eight EF-10 blocks. Only EF-10 meets the
2.5 kg/yr MCSE goal. Neither test establishes local effectiveness.

## Joint targets

Count a hit when the same evaluation avoids at least 2,000 kg TN and
100 kg TP per year. The separate test on conditional means averages
annual mass over repetitions within inventory and parameter set before
testing the pair. These calculations exclude the EF-08 sediment target.

| Study | 340 individual hits, reference → weak | 340 conditional mean hits | 590 individual hits | 590 conditional mean hits |
|---|---:|---:|---:|---:|
| EF-08 | 26/32 → 21/32 | 13/16 → 10/16 | 25/32 | 14/16 |
| EF-10 | 73/128 → 45/128 | 19/32 → 11/32 | 128/128 | 32/32 |

In [block results](paired_blocks.csv), `mean_joint` uses conditional means.
Calculate MCSE as the sample standard deviation of paired block changes
divided by the square root of the block count. Individual 340 hit rates
fall by 15.63 percentage points (MCSE 3.13) and 21.88 points (MCSE 4.26).
Both miss the 2-point precision goal. These simulated frequencies cannot
establish regulatory attainment, even with zero observed spread.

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

For [EF-08](../../fivemile/factorial/readme.md), compare 340 and 590 in
L1P1E1 (2 blocks × 3 strategies × 2 inventories × 4 parameter sets ×
2 repeats). For [EF-10](../../fivemile/attainment/readme.md), reuse
`uniform_340` and `uniform_590_2522` from the five programs (8 blocks
× 1 inventory per strategy × 4 parameter sets × 4 repeats). Only the weak
cases need new runs if references are available.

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
