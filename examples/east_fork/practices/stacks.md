# How much does a second practice add?

## D21 · Count each hectare and kilogram once

On one hectare of the [statistical control](../statistical/deterministic/formulation.yaml),
cover crops alone avoid 9.000 kg TN/yr. Nutrient management alone avoids
8.875 kg TN/yr. Adding both stand-alone estimates gives 17.875 kg TN/yr.
That credits some of the same nitrogen twice.

The [sequence calculation](../../../scripts/east_fork_practice_stacks.py)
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

The [replay](../../../scripts/east_fork_practice_replay.py) takes the
first placement from each ten-unit inventory on the same cropped host.
It preserves the design and cost, renumbers the placements in each order
and saves them as framework inventory sources. The fourth study,
`inputs/study_stacks.yaml`, keeps all ten background sources and treats
only that host. It sets failure probability to zero and every pathway's
exposed fraction to one. The annual model records the outlet state
after each placement and the mass removed along each pathway.

Before publishing, the comparison checks the first and second benefits,
total benefit and shallow removal for each pollutant against the
full-performance rows in `stacks.csv`, scaled by the treated hectares.
The separate 329 control increases shallow TP export by **0.026 kg/ha/yr**
while reducing total TP export by **0.1768 kg/ha/yr**. Inspect the
`bmp_exposure` table in the [standard report](readme.md#run-or-reuse-the-comparison)
to see the negative shallow removal.

These rows assume a newly established cover crop and an additional
nutrient management change with the same fractional effect on residual
load. Use the single-practice row if the second change is already included
in the first estimate. A prospective comparison needs evidence of joint
response, including any fertilizer adjustments already attributed to rye.
The order in the table does not prescribe a planting calendar.

Keep no-till (329) as a single-practice control. The
[PLET 340 rows](../plet_rusle/deterministic/bmp_efficiency.csv) restrict
TP and sediment effects to high tillage. Applying those values after
conversion to no-till would violate their stated conditions. Reversing
the credit order would leave that issue unresolved. The statistical
table supplies no separate joint evidence. This diagnostic omits that
pair in either order. The existing mixed strategy remains unchanged.

## D22 · When establishment or performance varies

The nonzero failure probabilities in `stacks.csv` are analytical scenarios.
The saved annual study covers full performance only.

Treat nonparticipation as an inventory decision. A farm that declines
adds no new practice. An attempted placement with poor establishment
can still incur its booked cost. In the conditional calculation, a
failure retains a fraction `r` of every signed efficiency on that
placement. Complete failure (`r = 0`) gives zero additional response.
A negative efficiency moves toward zero, preserving the sign of any
remaining increase. These are performance assumptions. A measured
multi-year effect that already includes poor years may need no further
failure adjustment.

The [statistical](../statistical/stochastic/evaluation.yaml) and
[PLET](../plet_rusle/stochastic/evaluation.yaml) experiments share an
illustrative uniform failure probability range. Hold that probability
`p` fixed at 0.05, 0.15 or 0.25 in separate rows. Cross each with zero,
the [statistical fraction](../statistical/stochastic/formulation.yaml)
of 0.25 and the [PLET fraction](../plet_rusle/stochastic/formulation.yaml)
of 0.50. A separate full-performance case sets `p = 0`. Only the failure
convention changes. The statistical loads and efficiencies stay fixed.

For one practice multiply the full benefit by `1 − p + p × r`.
For two practices enumerate all four outcomes under independent events.
For a shared event both practices succeed or both fail. Compute each
outcome on residual loads before weighting by its probability. At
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
