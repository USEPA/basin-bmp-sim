# Would the same practice still win?

Compare no-till (329), cover crops (340) and nutrient management (590)
on the 309 Fivemile crop units. Choose **one pollutant and one program
constraint** before interpreting the results. A practice that reduces
more nitrogen on the same land can lose under a common spending limit
because the payment per hectare changes the area it can reach.

The endpoint is long-term annual mass avoided at the modeled crop source,
in kg/yr. Positive values mean less export. The review estimates neither
whole-watershed concentrations nor the performance of a particular farm.

Start with the [nine budget programs](../equal_budget/readme.md) or
[four paired decision studies](../science/readme.md) to run the YAML
directly. The [funding comparison](../science/economics.md) adds
[decision metrics](../science/decision_metrics.md) at multiple prices.
The framework generates plans with `BMPStrategy` for each block
and replays those plans across cases to examine ranking changes.

## Run the paired experiment

For a short check after installation, run one case and compare the nine
budget programs. Use separate output directories for each case.

```bash
basin-bmp-run examples/east_fork/science/decisions/study_clustered.yaml outputs/budget/clustered
basin-bmp-report outputs/budget/clustered
python -m examples.east_fork.tools.decisions outputs/clustered_metrics --budget outputs/budget --cases clustered
```

For a complete comparison, run the other three budget studies under
`outputs/budget/stochastic`, `outputs/budget/combined` and
`outputs/budget/susceptible`. Prepare the matched and prior-use studies.

```bash
python -m examples.east_fork.tools.enrollment outputs/blocks --blocks
```

Run the 16 studies in `outputs/blocks/studies.csv` using the
[batch instructions](../research/workflows.md). Then combine the four cases.

```bash
python -m examples.east_fork.tools.decisions outputs/paired --budget outputs/budget --enrollment outputs/blocks/runs
```

The complete grid covers 24 programs, including six prior-use alternatives
for 329 and 340, with a 1,400-acre matched limit and a separate $87,990
public cap. Selection cannot use simulated load maps. Each of two independent
blocks crosses two inventories per program, two maps, two shared response
profiles and two implementation replicates. That gives 32 evaluations per
program and case, or 3,072 across the grid. Each evaluation returns all
three pollutants. Two blocks provide only one degree of freedom for error.

### Historical designs

The previous standalone review used six uniform-offer programs for 768
evaluations on the same short grid. The expanded four-block design with
eight inventories, four landscapes, three profiles, two implementation
draws and 24 programs required 73,728 evaluations. The original combined
demonstration reused the first block's stochastic pilot result and
defaulted to one decision block. Its `index.html` and `decisions.pdf`
are archived outputs. Check `pricing` in the archived manifest and each
block's `design.json` for the specific rates and dimensions. Replaying
saved studies adds no independent draws.

## Compare funding cases

Use the [funding comparison](funding.md) to price the saved treatments,
inspect overruns, then regenerate enrollment with the same physical
roots and eligibility at each new price. The annual model evaluates
changed plans. The existing decision review remains intact.
The [590 payment comparison](nutrient_prices.md) reports nutrient management
minus no-till and the change in that gap relative to county standard.

## Reuse saved evaluations

To rebuild the precision tables from an archived decision review,
provide its directory with the manifest, including all recorded files.
For a full demonstration, point to its `decisions` subdirectory.
The command verifies the source, then writes a new compact review.

```bash
python -m examples.east_fork.tools.decisions outputs/updated --from-review outputs/fivemile_choices
python -m examples.east_fork.tools.decisions outputs/updated --verify
```

This reads the saved evaluation and variance tables without running
new simulations or changing the original files. Changing prices or
limits requires a fresh experiment. For the original Patch 06 review,
verification recognizes the exact archived input fingerprint. Reanalysis
labels those results as statewide standard and preserves the original
input hashes. Keep the source for
the native study databases and replay inputs. The new manifest records
the source manifest's SHA-256 as `summary_of`. Counts and seeds carry
over unchanged. Combining a summary with its source would count the
same simulations twice.

The manifest records the seed policy. Historical reviews also used a
different selection algorithm. Even the first block can change at the
same seed. Reanalyze historical evaluations here or replay their
`inventory_source` studies. For new enrollment under alternative prices, prepare the
[price studies](../research/workflows.md) separately.

For an independent check, select a fresh seed and fixed design before
looking at new results. For example, the historical eight-block design
for six uniform programs required 3,072 annual evaluations. Its 128
paired draws per case and program shared just 16 response profiles.

## What changes across the four cases?

Each row builds on the preceding one. Read adjacent rows to isolate an
added assumption. Compare every row with the first for the cumulative
effect. These are separate sensitivities with no assigned probabilities.

| Case | Assumptions in addition to the preceding row |
|---|---|
| `stochastic` | Start with the pilot's persistent field load maps, fixed pathway fractions, uncertain signed effects, shared failure probabilities and placement-level failures. |
| `combined` | Keep each parcel's total. Vary TN and TP pathway fractions on the same maps, using the pilot's wide setting. Surface and conditional shallow beta draws have concentration 8. TSS remains entirely on the surface. |
| `clustered` | Introduce [partial sharing within 1 km cells](../pilot/land.md#spatial-sharing-among-crop-units). Each parcel and pollutant uses the group load draw with probability 0.7. Marginal distributions are preserved. A realized landscape total can change. |
| `susceptible` | Treat the nutrient management shallow TP coefficient as conditional on the mass susceptible to this intervention. A field has zero susceptible mass with probability 0.2, otherwise its share follows a beta distribution with mean 0.625 and concentration 12. All other treatment responses stay unchanged. |

The reference maps have expected annual rates of 25 kg TN, 1.3 kg TP
and 250 kg TSS per hectare. Surface, shallow and deep shares for TN and
TP average 30%, 40% and 30%. The shared response profile contains effect
draws and a failure probability sampled uniformly from 5% to 25%. A
failed placement retains one quarter of the effect. Each fixed
inventory, map, response and replicate combination uses the same
evaluation seed across cases and alternatives. Failure events also
depend on field and practice identity. Distinct practices can fail on
different fields even when the scientific assumptions match.

The last case tests a **hypothetical interpretation** of the 0.10–0.40
shallow TP effect range. Expected susceptibility is 0.8 × 0.625 = 0.5.
This does not estimate a Fivemile share. A measured net effect that
already includes legacy sources would need a separate conditional
estimate before applying such a factor. See the [field evidence](../practices/field_evidence.md).
[Hydraulic contact at waterways](../pilot/load_contact.md) and [wetland
bypass](wetland.md) apply to different installations. Neither multiplies
the crop effects. The site-permutation experiment separately checks
what happens when the largest sediment loads have the least contact.

## Read the tables

All native comparisons write `block_metrics.csv`, `estimates.csv` and
the corresponding case JSON. The following additional tables require
the complete four-case comparison with enrollment or a compatible
archive.

- **scores.csv** gives avoided-load means and empirical 5th, 50th and
  95th percentiles, mean treated hectares, public cost, frequency of an
  increase, and attainment of the pilot's illustrative thresholds of
  2,000 TN, 100 TP and 40,000 TSS kg/yr. Each threshold applies to its own
  pollutant only. All frequencies are conditional on the named design.
- **pairs.csv** subtracts the higher practice code's avoided load from the
  lower code's within each paired draw. A positive 340 minus 590 difference
  favors cover crops. A strict reversal requires opposite signs relative
  to the reference for the same draw. A tie within 10⁻⁹ kg/yr contributes
  zero to the reversal count and stays in the denominator.
- **enrollment.csv**, when requested, compares offer rules within practice
  and constraint, including drainage minus area. Prior-use rows compare
  exclusion with the ordinary spending cap. Read the left and right labels
  before interpreting a sign.
- **evaluations.csv** retains the paired baseline and scenario loads,
  physical inventory hash, price, area and draw identifiers. Preserve
  64-bit seeds as text or exact integers. Join on block, inventory,
  landscape, response profile and replicate before changing the case or
  program label.
- **variance.csv** retains the framework's [crossed components](../../../docs/crossed_factor_analysis.md)
  separately by block. With several maps, eight terms distinguish map,
  response, plan, their interactions and within-cell variability. A single
  map leaves the coarser four-term partition. The within-map plan spread
  is in kg/yr. Its square is already included in the partition.

### Two ways to measure a wrong choice

The practice with the highest **mean** receives `choice`. Its frequency
of winning outright is `best`. A tie for first counts separately in
`tied_best`. The share of all draws where the unique winner differs from
the reference draw's unique winner is `change_rate`. Ties are excluded
from the numerator.

For each practice, `regret_kg_yr` averages the difference between the best
realized reduction and that practice's reduction in the same draw. This
hindsight benchmark assumes perfect information. In contrast,
`reference_loss_kg_yr` compares the best mean in a case with the mean
achieved by retaining the reference's best fixed practice. It is blank
when the reference has several tied leaders. A zero reference loss can
coexist with frequent draw-level reversals.

### Did an assumption change the advantage?

In `precision.csv`, select matched land and phosphorus. Compare avoided
phosphorus under no-till or cover crops minus avoided phosphorus under
nutrient management. Subtract the preceding case's difference from each
gap. A positive change means the named practice gained ground. It can
still trail nutrient management.

For example, if no-till avoids 60 kg/yr less than nutrient management
and then avoids 25 kg/yr less, the gap moves from −60 to −25 kg/yr.
The change is +35 kg/yr. Compare both estimates with their own numerical
errors. Subtract the two gaps **within each paired draw**, then average
within independent blocks. Adding errors as if the cases used separate
samples would discard their covariance.

- **precision.csv** gives each practice contrast and its standard error.
  `step_kg_yr` and `step_mcse_kg_yr` measure the incremental change
  following `previous`. The first case leaves these blank. A strict
  reversal in `step_reversals` compares adjacent cases. The denominator
  for `step_reversal_rate` includes ties. Reversals in `pairs.csv` always
  compare against the original reference.
- **block_pairs.csv** shows each block's mean and paired change.
  `without_kg_yr` is the overall mean after omitting that block. Its
  extremes appear as `loo_min_kg_yr` and `loo_max_kg_yr` in the summary.
  A range crossing zero flags sensitivity to one block. An individual
  block can disagree with the other blocks even when every omission
  leaves the overall sign unchanged.
- **response_pairs.csv** averages over the inventories, maps and events
  for one shared response profile. Here `without_kg_yr` omits only that
  profile and weights every remaining profile equally. The block that
  loses the profile receives less weight. Profiles in a block reuse the
  same maps and physical plans. They help locate influential inputs but
  cannot be counted as independent repeats of the whole study.

Use the [input check](../pilot/precision.md#matched-land-phosphorus-check)
to distinguish a surprising draw from the expectation of the model.

### How certain is a difference?

The [paired analysis](../tools/decisions.py) uses the
[framework's replication functions](../../../docs/independent_replications.md)
for block-level comparisons. The published budget studies request
independent replications. The enrollment studies already separate blocks
and inventory IDs. Each uses a whole-field count derived from the
unrestricted order or a prior-use mask applied before the draw.
Match each block's plans across all four cases. Adding replications to
the split enrollment files would change the design.

For each paired contrast, compute one mean difference per block. The
Monte Carlo standard error is the sample standard deviation of those
means divided by the square root of the block count. The same procedure
applies to the reported scores and frequencies. Error fields are blank
for one block. A false `stable_sign` flags block means that do not all
agree strictly in sign. Agreement alone cannot establish precision,
especially for rare events. The 5th–95th percentile range describes the
spread of simulated outcomes. It is not a confidence interval for the
mean. Set a material difference and acceptable error before drawing
conclusions from a larger run.
