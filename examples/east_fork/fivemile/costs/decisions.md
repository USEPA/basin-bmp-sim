# Would the same practice still win?

A practice with a lower payment per acre may reach enough extra fields
to change the ranking under a public cap. Compare no-till (329), cover
crops (340) and nutrient management (590) on 309 Fivemile crop units.
Choose one pollutant and constraint. Positive avoided kg/yr means less
annual export at the crop source.

Start with the [nine budget programs](../../equal_budget/readme.md) or
[four paired studies](../../science/readme.md). The [funding comparison](../../science/economics.md)
adds [decision metrics](../../science/decision_metrics.md) at other prices.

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
[batch instructions](../../research/workflows.md). Then combine the four cases.

```bash
python -m examples.east_fork.tools.decisions outputs/paired --budget outputs/budget --enrollment outputs/blocks/runs
```

Each of 24 programs uses a 1,400-acre limit or its own $87,990 cap.
Six exclude assumed prior users of 329 or 340. Selection ignores
simulated loads. Each of two independent blocks crosses two plans,
two maps, two response profiles and two implementation repeats.
That gives 32 evaluations per program and case, or 3,072 in all.
Each evaluation returns three pollutants.

## Compare funding cases

The [funding comparison](funding.md) reprices saved fields and then
enrolls again under six schedules with the same seeds and eligibility.
The [expanded comparison](programs.md#shared-annual-results) reuses
county results where fields stay fixed. The [590 test](nutrient_prices.md)
reports nutrient management minus no-till at each price and the change
from the county gap.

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

Annual rates average 25 kg TN, 1.3 kg TP and 250 kg TSS per hectare.
Nutrients average 30% surface, 40% shallow and 30% deep. Response profiles
include signed efficiencies and a uniform 5–25% failure probability.
Failed placements retain a quarter of the effect. Draws share seeds
across cases, but failure also depends on field and practice identity.

The last case applies the 0.10–0.40 shallow TP effect only to a
hypothetically susceptible share averaging 0.8 × 0.625 = 0.5.
[Field evidence](../../practices/field_evidence.md) does not establish
this share. Applying it to a measured effect that already includes
legacy P could discount that mass twice. [Waterway contact](../pilot/load_contact.md)
and [wetland bypass](../../science/wetland/readme.md) apply only to those
installations.

## Read the tables

Each `tools.decisions` run writes `block_metrics.csv`, `estimates.csv` and
a JSON report per case. A complete four-case run with enrollment adds
the tables below.

| File | Interpretation |
|---|---|
| `scores.csv` | Mean and 5th, 50th and 95th percentiles of mass avoided, area, public spending, export increases and target frequencies. Targets apply separately to TN (2,000), TP (100) and TSS (40,000 kg/yr). |
| `pairs.csv` | Lower practice code minus higher in avoided mass. Positive 340 minus 590 favors cover crops. Reversals require opposite signs relative to the reference on the same draw. Ties within 10⁻⁹ kg/yr remain in the denominator. |
| `enrollment.csv` | Differences between offer orders for one practice or between prior-use exclusions and the ordinary cap. Read left and right labels first. |
| `evaluations.csv` | Baseline and scenario loads, inventory hash, payment, area and draw IDs. Match block, inventory, map, response and replicate. Keep seeds as integers or text. |
| `variance.csv` | [Variance components](../../../../docs/crossed_factor_analysis.md) by block. Eight terms cover map, response, plan, interactions and within-cell variation. One map leaves four terms. The squared within-map plan spread is already included. |

### Two ways to measure a wrong choice

In `scores.csv`, `choice` flags the highest mean. `best` and `tied_best`
count outright and shared leads as fractions of all draws. `change_rate`
counts switches between unique winners over all draws.

- `regret_kg_yr` measures the mean shortfall from each draw's winner,
  assuming perfect hindsight.
- `reference_loss_kg_yr` measures the shortfall from the best mean if
  the program keeps the reference case's winner. A tied reference leaves
  this blank. Frequent draw-level reversals can coexist with zero loss.

### Did an assumption change the advantage?

In `precision.csv`, compare no-till minus nutrient management for
phosphorus on matched land. A shift from −60 to −25 kg/yr means
no-till gained 35 kg/yr but still trails. Subtract gaps within each
draw before averaging by block to retain their covariance.

- `precision.csv` gives paired gaps and standard errors. `step_kg_yr`
  and `step_mcse_kg_yr` compare adjacent cases and start blank.
  `step_reversals` also uses adjacent cases. `step_reversal_rate` keeps
  ties in the denominator.
- In `block_pairs.csv`, `without_kg_yr` omits one block. If the summary
  range from `loo_min_kg_yr` to `loo_max_kg_yr` crosses zero, the ranking
  depends on which block is omitted.
- In `response_pairs.csv`, `without_kg_yr` omits one shared response
  profile and weights the others equally. Its block then weighs less.
  Profiles share plans and maps, so they cannot count as independent blocks.

Use the [input check](../pilot/precision.md#matched-land-phosphorus-check)
to distinguish a surprising draw from the expectation of the model.

### How certain is a difference?

The [paired analysis](../../tools/decisions.py) uses the
[framework's replication functions](../../../../docs/independent_replications.md).
Match each block's plans across all four cases. Budget studies generate
replications. Enrollment files already encode block-specific counts and
masks, so adding replications breaks the pairing.

Monte Carlo standard error equals the sample standard deviation of
block means divided by the square root of the block count. Use paired
differences for contrasts. One block gives a blank error and two leave
one degree of freedom. `stable_sign` checks strict agreement across
blocks. Even agreement can hide large uncertainty. The 5th–95th
percentiles describe how simulated outcomes vary. Use MCSE for the mean.
