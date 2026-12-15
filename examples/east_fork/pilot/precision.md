# How stable is the pilot comparison?

Two questions require different calculations. **What makes plans differ?**
Compare the four sources of variation inside a complete grid. **How much
would the reported estimate change if we simulated again?** Repeat the
entire experiment with independent seeds.

## D25 and D31 · Variation in the simulated outcomes

Keep the strategy, budget, pollutant, response assumptions and reporting
point fixed. In a balanced grid each inventory faces the same set of
shared parameter draws. A cell combines one inventory and one parameter
set. Replicates represent conditional outcomes for that cell. Apply the
long-term target **after** averaging over transient performance events.
A fraction meeting that target describes simulated long-term outcomes.
Annual reliability would require a separate experiment.

The [pilot helper](../../../scripts/east_fork_pilot_precision.py) accepts
an inventory × parameter set × replicate grid. It exchanges the first two
axes to use the [framework partition](../../../docs/uncertainty_analysis.md#summaries-and-finite-grid-variance-partition).
Let G denote the grand mean, I and P the inventory and parameter marginal
means, C the cell mean, and Y the replicate result. Each component below
is the average squared value of its deviation over the entire grid.

| Output share | Deviation | Question |
|---|---|---|
| Implementation | I − G | Which plans have higher or lower average benefits across shared assumptions? |
| Shared | P − G | Which shared assumptions shift average benefits across plans? |
| Interaction | C − I − P + G | Does a shared assumption affect some plans more than others? |
| Conditional | Y − C | How much do results vary when the plan and shared assumptions stay fixed? |

Each deviation averages to zero along the axes that define it. In a
complete equally weighted grid the cross products therefore average to
zero. The four mean squares add to the population variance of the observed
grid. Divide each by that variance to obtain a share. Constant results
have undefined shares, shown as blanks. A single level on an axis cannot
show variation along that axis.

These are descriptions of the simulated grid. A small number of replicates
can leave sampling noise in the cell means and inflate observed interaction
or marginal variation. Treat shares as clues for designing another run.
They cannot by themselves establish the causes of real-world uncertainty.
Keep distinct response scenarios separate unless their relative weights
have independent support.

## D26 and D27 · Precision from independent repeats

A block repeats the entire crossed experiment with fresh independent draws
on every random axis. Use the same design and grid size in each block.
Within each block preserve all planned pairings across strategies. For a
contrast calculate the signed difference first, retaining its sign even
if the favored strategy changes. For example, a common loading shift of
+100 kg/yr in both alternatives contributes zero to their difference.

Let B be the number of independent blocks and let x be the vector of B
block estimates. The reported point estimate is their arithmetic mean.
Independence makes the variance of this mean equal to the variance of a
single block divided by B. The Monte Carlo standard error (MCSE) is
therefore the sample standard deviation of x, using divisor B − 1,
divided by √B. For five block contrasts of −2, −1, 0, 1 and 2 kg/yr
the mean is zero and the MCSE is √(2.5 / 5) ≈ 0.71 kg/yr.

Using the number of individual cells as the sample size would treat
reused inventories and shared assumptions as fresh draws. The
[existing crossed bootstrap](../monte_carlo.md) instead resamples the two
axes of one grid. The pilot uses independent block means so that all
within-block dependencies survive the calculation.

Choose a positive **absolute** MCSE tolerance before interpreting each
quantity. For an attainment fraction a tolerance of 0.01 means one
percentage point. For annual avoided mass the tolerance is in kg/yr.
Assess the contrast of interest directly. Precise individual means alone
cannot resolve a small difference.

| Status | Interpretation |
|---|---|
| `few_blocks` | Fewer than five independent repeats. Withhold the precision decision. Show MCSE only when at least two estimates differ. |
| `constant_blocks` | At least five repeats all agree. Repetition cannot estimate the spread from these data. Leave MCSE blank, including for all hits or all misses. |
| `met` | At least five distinct runs, varying estimates and MCSE at or below tolerance. |
| `unresolved` | At least five distinct runs, varying estimates and MCSE above tolerance. |

Five blocks is a pilot reporting convention that requires at least four
degrees of freedom to rate precision. With few repeats, the MCSE itself
can vary substantially. Meeting the tolerance neither proves the sign of
a small contrast nor validates the model. No confidence limits are inferred.

If implementation dominates, draw more independent inventories. If shared
inputs dominate, draw more parameter sets. If conditional variation is
large, increase replicates and check whether the interaction shrinks.
To improve the precision check itself, add independent full blocks.
At fixed block size and stable variance, halving MCSE takes approximately
four times as many independent blocks. Confirm with a fresh run and leave
unresolved results visible.
