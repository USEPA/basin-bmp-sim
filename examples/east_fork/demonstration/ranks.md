# How often do cover crops outperform nutrient management?

On the same land, the assumed response ranges imply a **52.05%** chance of
a larger nitrogen benefit from cover crops when the practice coefficients
vary independently. Link the two practices at the same percentile on each
pathway and that chance becomes **62.50%**. These are mathematical
consequences of two hypothetical models of dependence. Field evidence
would be needed to choose between them.

## Why a small number of draws controls the ranking

For a given pollutant, both matched alternatives have the same positive
load-weighted area and expected performance factor in the
[statistical and linked response cases](../pilot/readme.md). Both factors
cancel when comparing signs. The size of the difference still depends on
them. In the default run, 12 blocks × 96 parameter sets give **1,152**
independent chances to change the sign. Adding more matched inventories or
conditional replicates repeats that ranking within each parameter set.
The [pilot](../pilot/precision.md) reports Monte Carlo error across blocks.

Apply this check only to nonempty matched plans with a positive common
factor and the same exposure on each pathway. In the current curves the
multiplier can be zero only at the zero percentile, which has probability
zero under a continuous draw. An empty plan would tie. Budget constraints
can select different fields and the mapped case changes exposure by
pathway. Both require a separate calculation.

## Work through the TN difference

Before the common factors, the mean for cover crops minus nutrient
management is 9 − 8.875 = **0.125 kg TN/ha/yr**. Multiply each symmetric
[efficiency half-width](../statistical/stochastic/bmp_efficiency.csv)
by its [pathway load](../statistical/deterministic/formulation.yaml).

| Pathway | Load, kg TN/ha/yr | Cover crop half-width | Nutrient management half-width | Linked difference half-width |
|---|---:|---:|---:|---:|
| Surface | 7.5 | 1.5 | 1.125 | 0.375 |
| Shallow | 10 | 2.5 | 2 | 0.5 |
| Deep | 7.5 | 1.125 | 1.125 | 0 |

With linked ranks each practice uses the same uniform draw on a pathway,
so only the difference in half-widths remains. Deep uncertainty cancels.
Let U and V be independent uniforms on [−1, 1]. Cover crops win when
0.125 + 0.375 U + 0.5 V > 0. For a fixed U the share of V values that
satisfy this is 0.625 + 0.375 U. Averaging over U gives **0.625**.

With independent ranks all six terms contribute. Each term is symmetric,
so subtracting it gives the same distribution as adding it. For any
number of nonzero half-widths, the [calculation](../../../scripts/east_fork_demo_ranks.py)
uses the following volume argument.

1. By symmetry the chance of a positive contrast equals the chance that
   the centered sum falls below the nominal difference. Shift each
   interval to start at zero. Its length is twice the half-width. Add the
   sum of half-widths to the nominal difference to obtain the limit L.
2. With n nonnegative coordinates whose sum is below L, successive
   integration gives a volume of max(L, 0) to the power n divided by n!.
   Each integration adds one power and divides by the new exponent.
3. Exclude regions where a coordinate exceeds its length. For each subset
   of coordinates subtract their lengths from L and recompute the volume.
   Subtract odd-sized subsets and add even-sized subsets, including the
   original volume for the empty subset. Divide by the product of lengths.

The calculation uses exact rational arithmetic on decimal inputs before
exporting probabilities. If every half-width cancels, use the sign of the
nominal difference directly. Otherwise a continuous sum has zero probability
of an exact tie. The simulation instead treats differences within
10⁻⁹ kg/yr of zero as numerical ties. A finite sample can also miss
possible outcomes. For example, the chance of a higher TN benefit from
329 than 340 under independent coefficients is about 4.47 × 10⁻⁹ even
though the default sample records no wins.
