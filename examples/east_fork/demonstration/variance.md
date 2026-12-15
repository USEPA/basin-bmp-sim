# Why can a four-replicate grid suggest a large interaction?

For cover crops on the matched plans, the original simulation assigns
about **10.1%** of nitrogen variance to the interaction of inventory and
shared assumptions. Integrating the same model over its assumed science
distributions yields **0.016%** for that interaction. The two numbers
describe different calculations.

With four replicates, a cell mean still contains some of the random
field differences. Even when the scientific model has almost no
interaction, those differences can make one plan look unusually good
under one shared setting. This is why the [finite-grid partition](../pilot/precision.md)
is a useful description of the simulation but cannot by itself
identify a physical cause. Under independent conditional draws, a
four-replicate mean retains a quarter of the conditional variance.
A conditional share near 41% can therefore leave roughly ten percentage
points in the cell means before separating the main effects.

The [analytical calculation](../../../scripts/east_fork_demo_variance.py)
keeps all 576 sampled plans with equal weight. It integrates the
hypothetical scientific distributions, including their dependencies.
It avoids sampling noise from a finite set of parameter or field draws.
The result remains conditional on the sample of plans and the model.
It differs from the block-weighted grid summary, which partitions
each block separately and pools the within-block sums of squares.

## How to reproduce the components

For a single practice let each selected field contribute its annual
mass at the center of every efficiency range. Exclude the common
performance multiplier for now. For a contrast, subtract the second
practice on that same field first. This retains covariance where the
two alternatives overlap. Zero hectares contribute zero.

Write the annual mass for plan $i$ as

$$Y_i = A \sum_f L_f\left(c_{if} + \sum_j w_{ifj}U_j\right).$$

- $c_{if}$ is the center in kg/yr before performance. Each $w_{ifj}$
  is a signed efficiency half-width multiplied by the corresponding
  baseline mass. Use the exposed area for that pathway.
- $U_j$ are independent uniforms on $[-1,1]$. Each has mean zero and
  variance $1/3$. Combine terms with the same rank before squaring.
  For the linked case, subtract the two practices' half-widths for each
  pathway. For the independent case, keep separate factors.
- $A$ is the shared performance factor. In the regional loading case
  it also includes the common load multiplier. Write $a=E[A]$,
  $v=\mathrm{Var}(A)$ and $b=a^2+v$.
- $L_f$ are independent field load multipliers with mean one and variance
  $s^2$. Set them all to one in the regional case. For a linear quantile
  segment with endpoint multipliers $x,y$ and probability length $d$,
  integrating its square gives $d(x^2+xy+y^2)/3$. Sum these terms and
  subtract one to get the variance of the normalized curve.

The factor groups are mutually independent under the pilot assumptions.
Let $C_i=\sum_f c_{if}$ and $W_{ij}=\sum_f w_{ifj}$. Below, averages
and variances over $i$ use the observed plan distribution with divisor
equal to the number of plans. The expected benefit is $a E_i[C_i]$.

| Component | Variance in squared kg/yr |
|---|---|
| Implementation | $a^2 \mathrm{Var}_i(C_i)$ |
| Shared inputs | $v(E_i[C_i])^2 + (b/3)\sum_j (E_i[W_{ij}])^2$ |
| Interaction | $v\mathrm{Var}_i(C_i) + (b/3)\sum_j \mathrm{Var}_i(W_{ij})$ |
| Conditional field differences | $bs^2 E_i[\sum_f(c_{if}^2 + \sum_j w_{ifj}^2/3)]$ |

Averaging over fields' load multipliers first leaves the shared response
for each plan. Averaging this response over the shared inputs gives
the plan effect. Averaging over plans gives the shared effect. The
remaining interaction uses the centered plan coefficients. Independent
field deviations contribute their variances separately. The four terms
sum to the total variance. Divide by that total for shares, leaving
shares undefined if every outcome is identical.

## A different question about implementation

Suppose a planner can compare many candidate plans on the **same map**
of field loading rates. Hold effectiveness at its mean. Uniform loads
give plan variance $a^2\mathrm{Var}_i(C_i)$. If each field instead has
a persistent multiplier and the whole map stays fixed across offers,
the expected variance across plans is

$$E_L[\mathrm{Var}_i(Y_i\mid L)] =
a^2\left(\mathrm{Var}_i(C_i) + s^2\sum_f\mathrm{Var}_i(c_{if})\right).$$

This follows by centering each field's contribution across plans before
taking the second moment over maps. Independence removes the cross
products of different fields' load deviations. In the regional case a
single map multiplier scales every plan, so multiply the uniform-load
plan variance by its second moment instead.

In `variance.csv`, compare `mean_load_plan_sd` with
`fixed_map_plan_rms_sd`. For uniform matched cover crop TN, they are
73 and 692 kg/yr. The second is the square root of an average variance.
It is a separate conditioning experiment. Adding it to the four
components would double count variability. Actual spatial autocorrelation,
observed loading maps and farmer preferences could all change the result.
