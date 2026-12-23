# How much does a second practice add?

## D21 · Count each hectare and kilogram once

On one hectare of the [statistical control](../statistical/deterministic/formulation.yaml),
the two practices together avoid **14.63 kg TN/yr**. Adding their separate
benefits gives 17.875 kg TN/yr and counts some nitrogen twice.

The [annual study](../tools/responses.py)
uses the [fixed illustrative efficiencies](../statistical/deterministic/bmp_efficiency.csv)
and [serial treatment rule](../../../docs/bundled_models/bmp_simulation.md#serial-stacking).
Each practice acts only on the remaining mass **in each pathway**. For
example, the surface TN load starts at 7.5 kg/ha/yr. Cover crops remove
35%, leaving 4.875. Applying the nutrient management fraction of 30% to
that remainder avoids another 1.4625. Summing over all three pathways
gives the following results at full performance.

| Order of credit | First benefit | Additional benefit | Total kg TN/ha/yr |
|---|---:|---:|---:|
| Cover crops then nutrient management | 9.000 | 5.63125 | 14.63125 |
| Nutrient management then cover crops | 8.875 | 5.75625 | 14.63125 |

Both rows describe one unique hectare and two practice-hectares. Changing
the accounting order reallocates credit. The total stays equal because
the fractions are fixed and multiply within each pathway.

The [replay](../tools/responses.py) treats only the first common host
from the ten-unit plans. `inputs/study_stacks.yaml` keeps all ten sources,
the original costs and designs, full exposure and zero failure risk.
Reversing the order renumbers placements.

Use the decline in outlet 1 load after each placement to measure its
added benefit. Check that the sum equals both the total outlet decline
and the reduction on the treated host. Divide by treated hectares.
`stack_states.csv` links each result to its saved run.

The separate 329 control increases shallow TP export by **0.026 kg/ha/yr**
while reducing total TP export by **0.1768 kg/ha/yr**. Inspect the
`bmp_exposure` table in the [standard report](readme.md#run-or-reuse-the-comparison)
to see the negative shallow removal.

The calculation assumes a new cover crop and a separate nutrient
change acting on the remaining load. Check joint response before
crediting fertilizer adjustments already attributed to rye. The table
shows accounting order only.

No-till (329) remains a separate control. The [PLET cover crop rows](../plet_rusle/deterministic/bmp_efficiency.csv)
require high tillage for TP and sediment credit. Changing the order
cannot make those conditions compatible with no-till. The statistical
table supplies no separate evidence for that pair.

## D22 · When establishment or performance varies

The [conditional summary](../tools/responses.py) weights 32 evaluations
from ten studies. One runs five alternatives at full performance.
At each of three reduced fractions, three studies reduce all practices,
340 alone or 590 alone. Both stacking orders are tested.

For example, `inputs/study_stacks_r25_340.yaml` retains 25% of each
signed cover crop coefficient and all of the 590 effect. Read
`reduced_cps` for the imposed conditions. Random failures are disabled,
so the model's `failed` flag cannot identify these states.

A farmer declining an offer adds no placement. Poor establishment
after placement still incurs its booked cost. A failure retains a
fraction `r` of every signed effect, including adverse effects. At
`r = 0` the practice has no effect. Check whether measured multi-year
performance already includes poor years before applying this adjustment.

The [statistical](../statistical/stochastic/evaluation.yaml) and
[PLET](../plet_rusle/stochastic/evaluation.yaml) experiments share an
illustrative uniform failure probability range. Hold that probability
`p` fixed at 0.05, 0.15 or 0.25 in separate rows. Cross each with zero,
the [statistical fraction](../statistical/stochastic/formulation.yaml)
of 0.25 and the [PLET fraction](../plet_rusle/stochastic/formulation.yaml)
of 0.50. A separate full-performance case sets `p = 0`. Only the failure
convention changes. The statistical loads and efficiencies stay fixed.

As a check for one practice, multiply the full benefit by `1 − p + p × r`.
For two independent events, the full, mixed and both-failed states
receive weights `(1 − p)²`, `p × (1 − p)` for each mixed state and
`p²`. For a shared event only full performance and joint failure
receive weight, with probabilities `1 − p` and `p` respectively. At
`p = 0.15` and `r = 0.25`, independent events give 13.31 kg TN/ha/yr
for the pair and a common event gives 13.08. In `stacks.csv`,
`within_field` distinguishes these assumptions. Each mean averages
transient events at one fixed probability. The three probabilities
are sensitivity points. Avoid pooling them as equally likely outcomes.

The final two columns isolate **spatial dependence**. Compare annual
variation in the per-hectare mean across two equal fields with identical
plans. Independent fields reduce the standard deviation by a factor
of √2. A fully shared shock leaves it unchanged. For cover crops alone
at the same settings, both means are 7.99 kg TN/ha/yr, with standard
deviations of 1.70 and 2.41 respectively. These are conditional annual
spreads under hypothetical establishment stress. They omit uncertainty
in the long-term mean, weather-driven changes in loading and persistent
differences between farms.
