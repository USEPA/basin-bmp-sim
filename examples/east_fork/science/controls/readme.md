# How do load rates, pathways and susceptibility affect crop exports?

These nine reduced studies hold the nominal [signed effects](efficiency_fixed.csv)
fixed and disable failures. The statistical model evaluates the same
309 crop units as the [decision comparison](../readme.md). Use the
first physical draw to keep the control small. Each case runs independently.

```bash
basin-bmp-run examples/east_fork/science/controls/study_loads.yaml outputs/fivemile_loads
basin-bmp-report outputs/fivemile_loads --diagnostics
```

Use each linked study with a new output directory. The first seven
include all three practices on the same 46 uniform-offer fields plus
two cover crop programs under separate $87,990 caps, one targeting by
area and the other by mapped drainage. The last two use only the
matched nutrient management plan. All use inventory ID 1. The 46-field
limit is valid only for that ID and seed 12701.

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

The eight variable cases use the same two landscape seeds as block 1
of the decision comparison. The 69 annual evaluations include 5 fixed,
60 across the next six cases and 4 susceptibility tests. They are
controlled comparisons. They provide no independent precision estimate.

## Inspect the mechanism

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

The fixed and regional parcel packages and nominal response table come
from the archived Fivemile pathway review (East Fork 03). They preserve
the physical crop units used by the [enrollment study](../../equal_budget/enrollment.md).
See the [pilot assumptions](../../research/pilot/readme.md#can-pathway-shares-reverse-a-ranking)
and [susceptibility rationale](../../research/pilot/readme.md#nutrient-management-and-shallow-phosphorus).
