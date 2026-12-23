# Monte Carlo precision for East Fork attainment

## Choose the question before counting successes

How often does a single outcome meet both nutrient targets? Count
`hits` among `evaluations`. Does the average outcome meet both? Count
`mean_hits` among `conditional_means`. The second calculation averages
mass over implementation repeats for each plan, load map and response
profile **before** testing thresholds. Neither estimates compliance
across observed weather years.

After the [three comparisons](../studies.md), run these checks on the
saved results.

```bash
python -m examples.east_fork.tools.comparisons attainment outputs/east_fork/watershed_cultivated/runs/mixed_300
python -m examples.east_fork.tools.comparisons attainment outputs/east_fork/monitoring/runs/uniform_budget_340 --tss 40000
```

The [reader](../tools/comparisons.py) uses the saved thresholds.
Counts prefixed with `affordable_` also require the plan to fit the
budget. They are null without a budget. The cover crop study meets both
nutrient targets in 11/16 evaluations and 5/8 conditional means.
`--tss` adds a separate test that also requires the sediment reduction.

To reproduce EF-2, run the [historical EF-3 study](../watershed/study_combined.yaml)
in `outputs/east_fork/watershed_combined` and select inventory 1.

```bash
python -m examples.east_fork.tools.comparisons attainment outputs/east_fork/watershed_combined/runs/mixed_300 --inventory 1
```

This gives 6/8 individual nutrient hits and 3/4 mean hits. Omitting
`--inventory 1` gives 19/24 and 9/12. These values are for the original
areas and loading curves. They do not describe the cultivated case.

## Independent blocks for shared maps and response profiles

Two maps crossed with two profiles give four combinations that share
inputs. Treating those combinations as independent understates the
dependence. For each independent block, subtract the two programs' paired
estimates. The **Monte Carlo standard error (MCSE)** is the sample
standard deviation of the differences divided by the square root of the
block count. One block supports a descriptive comparison only.

Redraw maps between blocks. Align shared seeds within a block and verify
inventory hashes when plans are fixed. Count the original block once.

For a pilot with `B` blocks, MCSE `e` and desired error `g`, plan for
about `ceil(B × (e / g)²)` total blocks. Recheck precision on fresh blocks
under the same design. In the [deep phosphorus comparison](../fivemile/deep.md),
eight blocks gave an MCSE of 7.86 kg/yr for the shift in benefit. A goal
of 5 kg/yr suggests 20 blocks. The ranking under either assumption
has a larger error than the shift itself.

## Two-axis bootstrap for exchangeable draws

Use the [bootstrap](../tools/comparisons.py) only for a complete, equally
weighted grid with independent inventory and parameter draws. The
[original statistical control](../docs/watershed_reference.md) has 100
inventories × 5 shared parameter draws × 2 repeats. Its 1,000 outcomes
reuse both axes, so an independent binomial calculation is inappropriate.
The two fixed controls have three inventories and one parameter setting.
The stochastic PLET control has three inventories and two parameter sets.

Enter 1 for success and 0 for failure. For a target plus budget decision,
check both conditions together. Resolve unknown costs before scoring.

## Calculation

1. Average repeat indicators within each cell. The mean of these cell means is the estimated success fraction.
2. Sample inventory rows and parameter columns independently with replacement. Cross those rows and columns, keeping all repeats together. A single parameter setting stays fixed.
3. Report the 2.5th and 97.5th percentiles of the resampled means (8,192 draws, seed 42 by default).

For paired comparisons, subtract the two indicator grids as signed
integers **before** resampling. Match inventory, parameter and repeat
IDs and check [shared seeds](../../../docs/uncertainty_analysis.md).

The MCSE is the exact standard deviation of the empirical bootstrap distribution. Only the percentile limits depend on the bootstrap seed. With \(n\) inventories, \(m\) parameter sets and cell means \(C_{ij}\), let \(G\) denote the grand mean, \(A_i\) and \(B_j\) the row and column means minus \(G\), and \(D_{ij}=C_{ij}-G-A_i-B_j\). The three centered terms are uncorrelated under independent empirical sampling of rows and columns. Thus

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
