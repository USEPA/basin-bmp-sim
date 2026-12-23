# What changes the Fivemile comparison?

Compare the same nine $87,990 programs on 309 crop units as the
[equal-budget example](../equal_budget/readme.md). Change one assumption
at a time to see whether differences come from field loads, flow paths,
spatial clustering or the share of phosphorus a practice can affect.
Read the [monitoring comparison](../monitoring/readme.md) first for a
smaller example.

| Question | Guide |
|---|---|
| Which studies, inputs and outputs go together? | [Reproduction](../research/reproduction.md), [decision metrics](decision_metrics.md) |
| What if funding changes? | [Price experiment](economics.md), [input preparation](price_inputs.md) |
| Which assumptions alter field response? | [Crop controls](controls/readme.md), [eight matched combinations](../fivemile/factorial/readme.md) |
| How much mass reaches treatment? | [One waterway](waterway/readme.md), [12 waterways](load_contact/readme.md), [connected wetland](wetland/readme.md) |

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

The first two cases set `load_group_probability: 0` for independent
field rates. Pathway changes preserve field totals. Clustering changes
dependence and can change sampled totals. With independent linear
responses, these changes can affect spread and target crossings while
preserving expected avoided mass.

The last case uses the [equal-budget formulation](../equal_budget/formulation.yaml).
Only shallow TP for 590 changes from `clustered`. Susceptibility is zero
20% of the time, otherwise beta with mean 0.625 and concentration 12.
This halves the expected shallow response. Use [half and variable](controls/readme.md)
to separate that shift from field variation. See the [rationale](../fivemile/costs/decisions.md#what-changes-across-the-four-cases).
No case probabilities are assigned. Count the shared first block of
`susceptible` and the equal-budget study only once.

The [programs](strategies) cross three offer rules with no-till (329),
cover crops (340) and nutrient management (590). Each block crosses two
inventories, two load maps, two response profiles and two conditional
repeats (16 annual source evaluations per program, unit delivery).
Nine programs × two independent blocks give 288 evaluations per case,
1,152 overall.

## Read the paired estimates

Here `all_targets` requires annual reductions of 2,000 kg TN, 100 kg TP
and 40,000 kg TSS together. The monitoring study tests only TN and TP.

Filter `report/replication_estimates.csv` for `TP_export`, location
`1` and quantity `change`. Each change equals scenario minus baseline.

- **One strategy.** A negative mean means less TP exported (kg/yr).
- **Two strategies.** The contrast equals left change minus right change.
  A positive value with `uniform_budget_329` left and `uniform_budget_590`
  right favors nutrient management.

See `replication_means` in `report/replication_summary.json`. Monte Carlo
standard error is the sample standard deviation of paired block differences
divided by the square root of block count. Two blocks give just one degree
of freedom. Choose [independent replications](../../../docs/independent_replications.md)
for a stated precision goal and change `independent_replications.count`
consistently across cases.

Within each block's `report/decision_report.json`, locate `TP_export`,
`1`, `change` and `crossed_factor_variance` in `uncertainty_metrics`.
The eight [components](../../../docs/crossed_factor_analysis.md) sum to
the grid's population variance. The within-map inventory statistic
summarizes two of them. These describe simulation variability only.

## Extend the four cases to all 24 alternatives

Each new draw needs a fresh count of whole fields fitting 1,400 acres.
Prior use can vary by block and inventory. The [preparation tool](../tools/enrollment.py)
checks the nine programs and follows the [enrollment procedure](../equal_budget/enrollment.md)
to write inputs for 15 additional alternatives. It uses no model outcomes.

```bash
python -m examples.east_fork.tools.enrollment outputs/fivemile_inputs --blocks
basin-bmp-run outputs/fivemile_inputs/block_1/study_combined_1.yaml outputs/combined_b1_i1
basin-bmp-report outputs/combined_b1_i1
```

The commands above run one example. This PowerShell loop covers all
16 studies (two blocks × four cases × two inventory IDs).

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

The extension adds 1,920 evaluations for **3,072 overall**. Combine both
inventory IDs within each block before comparing blocks. Parent reports
cover only the nine budget programs. Adding replications to prepared
enrollment files would reuse stale acreage limits and eligibility lists.

| Block and ID | Uniform fields | Area fields | Drainage fields | Eligible 329 | Eligible 340 |
|---|---:|---:|---:|---:|---:|
| 1, 1 | 46 | 29 | 28 | 124 | 282 |
| 1, 2 | 41 | 32 | 25 | 116 | 287 |
| 2, 1 | 37 | 30 | 33 | 113 | 285 |
| 2, 2 | 52 | 29 | 29 | 130 | 281 |

[Block 1](../equal_budget/prior_use.csv) and [block 2](decisions/prior_use_block_2.csv)
use [hypothetical prior use](../equal_budget/enrollment.md#prior-use).
Redrawing eligible fields also changes offer order. Supply one ordered CSV
per block after `--masks` or use `--redraw-masks` for new hypothetical
flags from each physical seed. Repeating a CSV fixes that history.

Match block, inventory ID, landscape seed, response seed and replicate ID
across cases. Check `sampled_parameters` in the manifest plus retained
inventory hashes and payments. Each program should retain field order
and cost across cases. Different practices may fund different fields.
