# What changes the Fivemile comparison?

Start with the [monitoring comparison](../monitoring/readme.md) for the
three uniform programs and one geographically restricted offer. Return to
the four studies below to isolate scientific assumptions. All use the same
309 crop units, prices and placement rules as the [equal-budget example](../equal_budget/readme.md).
The installed framework generates the inventories, evaluates them with
the packaged statistical annual model and reports the results. Each
study has one evaluation definition. A case can be run on its own.

The [reproduction guide](../research/reproduction.md) connects the experiment
matrix to the study commands, enrollment inputs and retained results.

Use the [funding and decision comparison](economics.md) for the complete
price experiment, [price preparation](price_inputs.md) to run selected
studies directly, or [decision metrics](decision_metrics.md) to summarize
completed studies without rerunning the model.

For shorter experiments, the [crop controls](controls/readme.md)
separate loading rates, pathways and susceptible phosphorus. The
[grassed waterway](waterway/readme.md), [twelve-site comparison](load_contact/readme.md)
and [connected wetland](wetland/readme.md) track contact, bypass and
removal. Each uses its own scientific assumptions and reporting domain.

For a matched comparison of all eight combinations of field loads, nutrient
pathways and shallow TP susceptibility, run the [EF-08 factorial studies](../fivemile/factorial/readme.md).

## Four paired decision cases

Run from the repository root with a fresh output directory for each case.
Keep this folder alongside `equal_budget` if moving the examples.

```bash
basin-bmp-run examples/east_fork/science/decisions/study_stochastic.yaml outputs/budget/stochastic
basin-bmp-report outputs/budget/stochastic
basin-bmp-report outputs/budget/stochastic/replications/1
basin-bmp-report outputs/budget/stochastic/replications/2
```

Substitute the study name and output folder for each additional row.
The first report summarizes independent replications. The last two
produce plots and variance estimates for each individual block.

| Study | Change from the preceding case |
|---|---|
| [stochastic](decisions/study_stochastic.yaml) | Independent field loads with fixed pathway fractions, signed responses and placement failures |
| [combined](decisions/study_combined.yaml) | Vary the surface fraction and the shallow share of the remainder for each nutrient. Both beta concentrations are 8. |
| [clustered](decisions/study_clustered.yaml) | Each field and pollutant has probability 0.7 of using the shared load rate for its 1 km cell. |
| [susceptible](decisions/study_susceptible.yaml) | Only the susceptible part of shallow TP receives the effect of nutrient management. |

The first two cases set `load_group_probability: 0` to draw independently
from the grouped parcel file. Uncertain pathway shares conserve each
field's total. Clustering can change realized totals. The last case reuses
the [equal-budget formulation](../equal_budget/formulation.yaml). Its
first block reproduces that study. Susceptibility has a 20% chance of
zero, otherwise a beta draw with mean 0.625 and concentration 12. Only
CPS 590 TP should change from the clustered case. See the
[scientific rationale](../fivemile/costs/decisions.md#what-changes-across-the-four-cases).
The four cases have no assigned probabilities. The first three change
variability and dependence. Under independent, linear load and response
draws, mean-preserving changes can alter dispersion and the frequency of
a threshold crossing while leaving expected avoided mass unchanged. The
susceptible case also halves mean shallow TP response for 590. Separate
that change in mean from its field-to-field variability by comparing the
[half and variable controls](controls/readme.md). Count each shared first
block only once when estimating precision.

Each program has its own $87,990 public cap. The nine [strategy files](strategies)
combine three targeting rules with no-till (329), cover crops (340) and
nutrient management (590). Each case has two independent blocks. In a
block, each program has two generated inventories, two persistent load maps,
two response profiles crossed with the maps and two conditional replicates.
That gives 16 evaluations per program per block, 288 per case and 1,152
over all four. Each evaluation returns TN, TP and TSS at the crop source.
These are long-term annual loads with unit delivery.

## Read the paired estimates

Open `report/replication_estimates.csv` in the parent directory. Filter
on `TP_export`, location `1` and quantity `change`. With no right-hand
strategy, a negative mean is a reduction in kg/yr. With
`uniform_budget_329` on the left and `uniform_budget_590` on the right,
a **positive** value favors nutrient management. The framework subtracts
the changes, each defined as scenario minus baseline. Positive therefore
means more TP avoided by the right-hand strategy.

The parent uses the paired difference within each block. Its Monte Carlo
standard error (MCSE) is the sample standard deviation of the block
differences divided by the square root of the number of blocks. In
`report/replication_summary.json`, inspect `replication_means`. The two
blocks give just one degree of freedom for precision. A ranking can
change between them. Increase `independent_replications.count` consistently
across the four studies for more independent draws. Select the count
using a prespecified precision goal. See [independent replications](../../../docs/independent_replications.md).

For an individual block, open its `report/decision_report.json`. In a
strategy's `uncertainty_metrics`, find `TP_export`, `1`, `change` and
`crossed_factor_variance`. The eight components sum to the population
variance on that block's grid. The within-map inventory statistic
summarizes two of those components. See [crossed factors](../../../docs/crossed_factor_analysis.md).
The paired reports measure numerical uncertainty under the supplied assumptions.
Field validation is a separate question.

## Extend the four cases to all 24 alternatives

Each new physical root needs its own whole-field count under 1,400 acres.
Prior-use lists can also vary by block and inventory. The optional
[input preparation command](../tools/enrollment.py)
reads the native replication schedules, checks the nine physical definitions,
and uses the [enrollment procedure](../equal_budget/enrollment.md)
to produce separate ordinary studies for the other 15 alternatives.
The command only writes inputs. It uses no modeled outcomes and selects
no funded fields itself.

```bash
python -m examples.east_fork.tools.enrollment outputs/fivemile_inputs --blocks
basin-bmp-run outputs/fivemile_inputs/block_1/study_combined_1.yaml outputs/combined_b1_i1
basin-bmp-report outputs/combined_b1_i1
```

The example above runs one combination. Each of `block_1` and `block_2`
contains `study_<case>_<id>.yaml` for the four cases and IDs 1 and 2.
Use a fresh output directory for each of the 16 studies. This PowerShell
loop runs the complete extension from the prepared folder.

```powershell
$root = "outputs/fivemile_inputs"
Import-Csv "$root/studies.csv" | ForEach-Object {
    $study = "$root/$($_.study)"
    $out = "$root/$($_.output)"
    basin-bmp-run $study $out
    if ($LASTEXITCODE) { throw "Run failed for $study" }
    basin-bmp-report $out
    if ($LASTEXITCODE) { throw "Report failed for $out" }
}
```

Once all four budget cases have run under `outputs/budget/<case>`, join
the extension to the budget studies with the [decision reader](decision_metrics.md).

```bash
python -m examples.east_fork.tools.decisions outputs/paired --budget outputs/budget --enrollment outputs/fivemile_inputs/runs
```

The extension adds 1,920 evaluations, giving **3,072 decision evaluations**
including the nine replicated budget programs. Each extension report
covers one inventory. Compare both IDs within a block before aggregating
across blocks. The parent replication reports cover only the nine budget
programs. Giving the prepared enrollment files an additional replication
count would reuse obsolete acreage limits and eligibility lists.

| Block and ID | Uniform fields | Area fields | Drainage fields | Eligible 329 | Eligible 340 |
|---|---:|---:|---:|---:|---:|
| 1, 1 | 46 | 29 | 28 | 124 | 282 |
| 1, 2 | 41 | 32 | 25 | 116 | 287 |
| 2, 1 | 37 | 30 | 33 | 113 | 285 |
| 2, 2 | 52 | 29 | 29 | 130 | 281 |

The [block 1 flags](../equal_budget/prior_use.csv) and the
[block 2 flags](decisions/prior_use_block_2.csv) represent hypothetical
prior use. See [the enrollment guide](../equal_budget/enrollment.md#prior-use)
for how the flags determine which fields remain eligible.
The generator redraws from eligible fields, so the prior-use contrast
includes the change in offer order. For a different block count, supply
one flag CSV per block, in order, after `--masks`, or use `--redraw-masks`
to generate fresh hypothetical flags from each physical seed. Repeating a CSV holds
the assumed history fixed. Interpret precision conditional on that design.

For comparisons across cases use the block number, inventory ID,
landscape seed, response seed and replicate ID. Check `sampled_parameters`
in the run manifest, the inventory hash and public payment in retained
records. Each named program should keep its own field order and cost
across cases. The same budget can fund different fields for different
practices.
