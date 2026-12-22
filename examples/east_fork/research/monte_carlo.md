# Monte Carlo precision for East Fork attainment

## Choose the question before counting successes

For a particular inventory, map and response profile, a conditional repeat
resamples implementation outcomes. A hit in one such repeat and a hit on
the **mean mass over repeats** answer different questions. Both nutrients
must pass in the same evaluation or the same mean. Neither measure is the
fraction of observed weather years in compliance.

```bash
python -m examples.east_fork.tools.comparisons attainment outputs/east_fork/watershed_cultivated/runs/mixed_300
python -m examples.east_fork.tools.comparisons attainment outputs/east_fork/monitoring/runs/uniform_budget_340 --tss 40000
```

The [retained-record check](../tools/comparisons.py) reads detailed native
outputs with the saved thresholds. `hits` counts successes among
`evaluations`. `mean_hits` counts successes among `conditional_means`.
The two `affordable_` counts also require each inventory to fit the study
budget. They are null when no budget applies. Adding `--tss` puts a
second endpoint alongside the first. For cover crops the nutrient counts
are 11/16 individual outcomes and 5/8 means.

The historical EF-3 whole-host study supplies the former EF-2 grid
without a second run. Use the [whole-host reference](../watershed/study_combined.yaml)
and then run the following command.

```bash
python -m examples.east_fork.tools.comparisons attainment outputs/east_fork/watershed_combined/runs/mixed_300 --inventory 1
```

This gives 6/8 individual nutrient hits and 3/4 mean hits. Omitting
`--inventory 1` gives 19/24 and 9/12. These values are for the original
areas and loading curves. They do not describe the cultivated case.

## Independent blocks for shared maps and response profiles

The map and profile form crossed factors. Two maps crossed with two profiles
give four cells that share inputs. Resampling the four parameter IDs
independently breaks this design. Compute one estimate per independent
block, subtract paired alternatives **within** each block and divide the
sample standard deviation of those differences by the square root of the
number of blocks. With only one block, report descriptive results. Check
the block seeds, redraw the crossed landscape factor and keep shared random
inputs aligned. When comparing scenarios on fixed funded plans, verify
inventory hashes too. Keep the block containing the original seeds only once.

For planning, if B pilot blocks give MCSE e and the goal is g, a first
estimate is `ceil(B × (e / g)²)` total blocks under the same sampling
design. Re-estimate precision with fresh independent blocks. The estimated
requirement is itself uncertain. For example, the paired [deep TP
contrast](../fivemile/deep.md) has e = 7.86 kg/yr across eight blocks.
A 5 kg/yr planning goal suggests about 20 blocks for that contrast. The
uncertainty in either practice ranking is much larger. A smaller error on
the paired shift cannot establish a reliable ranking.

## Two-axis bootstrap for exchangeable draws

Use the [uncertainty helper](../tools/comparisons.py) with a complete, equally weighted **inventory × parameter set × replicate** grid. Enter 1 for a hit and 0 for a miss. For the joint decision a hit requires both the target and affordability. Resolve missing costs before computing a joint indicator. A missing cost cannot establish a miss.

The large statistical study evaluates 100 inventories under each of five shared parameter draws, twice per combination. Its 1,000 evaluations per strategy reuse the same inventories and parameter draws. A binomial calculation on 1,000 independent trials would ignore this dependence. The two small fixed studies use three inventories with one fixed parameter set. The stochastic PLET study has three inventories and two parameter sets. See the [experiment and seed rules](../../../docs/uncertainty_analysis.md).

## Calculation

1. Average the conditional replicate indicators within each cell. The overall estimate is the mean of the cell means.
2. Draw the inventory IDs with replacement. Independently draw the parameter-set IDs with replacement, using one column draw sequence across all sampled inventories. Cross the sampled rows and columns and keep all replicates together in each selected cell. A single parameter set stays fixed.
3. Summarize the resampled means with the 2.5th and 97.5th percentiles. The defaults use 8,192 bootstrap draws and seed 42. For a paired comparison, first subtract the two signed-integer indicator grids at matching inventory, parameter-set and replicate IDs. Resampling those differences retains the pairing. Check shared implementations and random streams before interpreting such a contrast.

The helper computes the exact standard deviation of this empirical bootstrap distribution as the Monte Carlo standard error (MCSE). Only the percentile limits depend on the bootstrap seed. With \(n\) inventories, \(m\) parameter sets and cell means \(C_{ij}\), let \(G\) denote the grand mean, \(A_i\) and \(B_j\) the row and column means minus \(G\), and \(D_{ij}=C_{ij}-G-A_i-B_j\). The three centered terms are uncorrelated under independent empirical sampling of rows and columns. Thus

\[
\mathrm{MCSE}^2 =
\frac{\operatorname{mean}_i A_i^2}{n}
+ \frac{\operatorname{mean}_j B_j^2}{m}
+ \frac{\operatorname{mean}_{ij} D_{ij}^2}{nm}.
\]

For example, if every inventory succeeds under the same two out of five parameter draws, the estimate is 0.4 and the bootstrap MCSE is \(\sqrt{0.4(0.6)/5}\), about 0.219. Additional copies of these inventories give no information about unobserved parameter draws.

## Interpretation

The calculation assumes exchangeable inventory draws, independent exchangeable parameter draws and cell-specific replicate streams. It measures simulation precision conditional on the model and design. It cannot quantify agreement with observations. The crossed bootstrap can overstate variability from interactions and replicate noise. Sparse independent levels can also miss tails. Treat the five-draw results as exploratory.

| Status | Interpretation |
|---|---|
| `crossed` | Both axes resampled. |
| `fixed_parameter` | Inventories resampled conditional on the sole parameter setting. |
| `few_levels` | MCSE only. A reporting convention withholds percentile limits below five inventories or with two to four random parameter sets. |
| `constant_cells` | All observed cell means agree. Resampling cannot resolve precision, including for all hits or all misses. |
| `single_inventory` | A single inventory provides no information on between-inventory variation. |
| `unresolved_limits` | The sampled percentiles coincide despite a positive MCSE. Both limits are withheld. |

Blank precision fields mean unavailable. Increase independent inventory or parameter draws when those levels limit inference. Extra conditional replicates alone cannot resolve the missing variation.

Run the [small-grid and exact resampling tests](../tests/test_comparisons.py) with `python -m pytest examples/east_fork/tests/test_comparisons.py`.
