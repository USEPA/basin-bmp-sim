# How do load rates, pathways and susceptibility affect crop exports?

Each study isolates one assumption on 309 Fivemile crop units. Hold
[signed effects](efficiency_fixed.csv) fixed and failures off. Compare
annual exports against the reference named in the table.

```bash
basin-bmp-run examples/east_fork/science/controls/study_loads.yaml outputs/fivemile_loads
basin-bmp-report outputs/fivemile_loads --diagnostics
```

Use a fresh directory per study. The first seven compare three
practices on the same 46 fields and two cover crop offers targeting
area or drainage, each capped at $87,990. The final two test only the
matched nutrient management plan. The 46-field limit applies to inventory
1 with seed 12701.

| Study | Question | Reference |
|---|---|---|
| [fixed](study_fixed.yaml) | What do uniform crop rates and fixed pathway shares imply? | One deterministic evaluation per program |
| [loads](study_loads.yaml) | What changes when each field draws its own persistent rate? | fixed |
| [paths_uniform](study_paths_uniform.yaml) | What if only the nutrient pathways vary widely? | fixed |
| [paths_narrow](study_paths_narrow.yaml) | How much does modest pathway uncertainty add? | loads |
| [paths_wide](study_paths_wide.yaml) | What happens with a wider split on the same field totals? | loads |
| [neighborhood](study_neighborhood.yaml) | What if fields sometimes use the same local rate? | loads |
| [regional](study_regional.yaml) | What if all fields share a single rate per pollutant? | loads |
| [half](study_half.yaml) | What if half the shallow TP is susceptible to CPS 590 everywhere? | loads |
| [variable](study_variable.yaml) | What if susceptibility varies by field and can be zero? | loads |

The 69 evaluations comprise 5 fixed, 60 across the next six cases
and 4 susceptibility tests. Variable cases share the two landscape
seeds from [decision block 1](../readme.md), so they provide no
independent estimate of precision.

## Inspect the mechanism

A negative export change means a reduction. Here `all_targets` requires
2,000 kg TN, 100 kg TP and 40,000 kg TSS avoided in the same annual outcome.

The report index at `report/diagnostics/index.json` identifies the
CSV for each strategy and table. In `background_pathways`, group by
seed, parcel and pollutant. The pathway masses should sum to the same
field total across `loads`, `paths_narrow` and `paths_wide`. TN and TP
use two beta draws for surface and conditional shallow shares. Both
concentrations are 80 in the narrow case and 8 in the wide case.
Suspended solids remain on the surface.

The fixed annual rates are 25 kg TN, 1.3 kg TP and 250 kg TSS per hectare.
Field-specific curves have these expectations. Probability zero on the
grouped input selects independent draws. The neighborhood case uses 0.7
for each field and pollutant in a 1 km cell. The regional case uses one
group and probability one. Sampled totals can differ between the three
spatial assumptions. For the same public budget compare
`drainage_budget_340` with `area_budget_340`. For the same land compare
the three `uniform_matched` programs.

The `loads` control applies a 25% effect to all shallow TP for 590.
The last two studies interpret 25% as conditional on the susceptible
mass. In `variable` a field has probability 0.2 of zero susceptibility.
Otherwise a beta draw has mean 0.625 and concentration 12. Its overall
mean of 0.5 matches `half`. Inspect `bmp_exposure` for the mass outside
that fraction. TN and TSS remain unchanged between these paired cases.

The fixed and regional parcel packages use the same physical crop units
as the [enrollment study](../../equal_budget/enrollment.md).
See the [pilot assumptions](../../fivemile/pilot/readme.md#can-pathway-shares-reverse-a-ranking)
and [susceptibility rationale](../../fivemile/pilot/readme.md#nutrient-management-and-shallow-phosphorus).
