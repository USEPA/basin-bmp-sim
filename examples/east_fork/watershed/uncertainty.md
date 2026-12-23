# What makes an East Fork BMP plan meet its targets?

The same three 300-placement mixed plans met both nutrient targets in **0 of 24**
evaluations with the reference rates and **13 of 24** with historical
rates. Seven of those 13 also fit the $600,000 budget. This comparison
shows how much the assumed loading curves matter for the decision.

## EF-3 · Apply field practices on mapped cultivated ground

Run [the cultivated study](study_cultivated.yaml) from the repository
root after installation. Use a new output directory.

```bash
basin-bmp-run examples/east_fork/watershed/study_cultivated.yaml outputs/east_fork/watershed_cultivated
basin-bmp-report outputs/east_fork/watershed_cultivated
python -m examples.east_fork.tools.comparisons attainment outputs/east_fork/watershed_cultivated/runs/mixed_300
```

**What counts as success?** Reduce annual total nitrogen (TN) by at
least 42,000 kg and total phosphorus (TP) by at least 2,500 kg in the
same outcome. For the budget test, also require the complete plan to
cost at most $600,000 in gross resources for one crop cycle. These
illustrative thresholds exclude suspended solids. The budget check
follows placement.

Compare [three programs](../studies.md) with 100 or 300 mixed placements
or 300 cover crops. Mixed plans randomly select a unit with equal weights,
then an eligible practice with equal weights among no-till (329),
cover crops (340) and nutrient management (590). Each practice incurs
a separate charge. The three `mixed_300` plans average 5,280.31
practice-hectares on 4,850.10 unique hectares. They cost $571,212.46,
$604,514.14 and $591,815.68. The mean hides the second plan’s overrun.

**Where does the mass come from?** Outlet 1 receives all exports from
[49,230.36 modeled hectares](../data/watershed/readme.md) (38.03% of
East Fork). The same 2,428 cultivated units qualify for treatment and
pricing. Other land continues to supply background loads. Unchanged,
additive sources outside the model cancel in paired mass differences.
Percentages use only the represented baseline. Check overlap before
adding [livestock loads](../livestock/readme.md).

**What varies?** Three plans × two maps × two response profiles × two
failure repeats give 24 evaluations per program (72 total). Each map fixes
rates, pathways and susceptibility. Each profile fixes efficiencies and
failure probability. The `attainment` command counts both individual
outcomes and the 12 means over failure repeats. Neither count describes
independent weather years.

### Read the report

Open `report/decision_report.json` under the run directory.

- Under `metrics → TN_export → 1 → change`, a negative value means less
  export. Negate the mean to get avoided TN. Reverse and negate interval
  endpoints. Read TP and suspended solids the same way.
- Under `decisions`, compare `all_targets` with `joint_budget_all_targets`.
  Check for zero or adverse effects before reading `cost_effectiveness`.
  In `report/figures/plot_index.json`, the budget plot uses ordered
  placements. A partial plan can fit even if the full plan exceeds the cap.
- Under `uncertainty_metrics → TN_export → 1 → change → crossed_factor_variance`,
  inspect the [eight components](../../../docs/crossed_factor_analysis.md).
  Each share depends on the selected inputs and ranges. Add maps to
  explore spatial variation, profiles for response and repeats for failures.
  Estimate Monte Carlo error from differences between paired strategies
  across [independent blocks](../../../docs/independent_replications.md)
  with fresh landscape seeds.

### Matched checks on physical and scientific assumptions

Reference means match Fivemile and the fixed controls at 25 kg TN,
1.3 kg TP and 250 kg suspended solids per hectare per year. These values
and practice effects need local verification. In particular, 590 may change
shallow loss of recent fertilizer while leaving older, deeper phosphorus
unaffected. Long-term soil management could affect both. Match the
[response evidence](../empirical/response/readme.md) to the practice,
pathway and time horizon.

Prepare three optional checks from the bundled crop mask. Each adds
72 evaluations using the same model.

```bash
python -m examples.east_fork.tools.land --watershed outputs/ef3_inputs
basin-bmp-run outputs/ef3_inputs/study_fixed.yaml outputs/ef3_fixed
basin-bmp-report outputs/ef3_fixed
basin-bmp-run outputs/ef3_inputs/study_historical_rates.yaml outputs/ef3_historical_rates
basin-bmp-report outputs/ef3_historical_rates
basin-bmp-run outputs/ef3_inputs/study_no_deep.yaml outputs/ef3_no_deep
basin-bmp-report outputs/ef3_no_deep
```

- **Fixed rates** remove field-rate variability at the same means.
  Pathway shares, susceptibility, efficiency and failure still vary.
- **Historical rates** use those reference values as medians. Means rise
  to 34.5 TN, 2.8325 TP and 508.75 suspended solids in kg/ha/yr. Both
  the means and the spread change.
- **No deep nutrient credit** sets deep TN and TP susceptibility to zero
  for all practices, preserving baseline mass and response draws.

The generated `study_cultivated.yaml` rebuilds the reference case.
Rerun it if the rebuilt and shipped plan hashes differ. Pair records by
strategy, inventory ID, parameter set and repeat. Check evaluation seeds,
inventory hashes and costs. Removing deep credit should also preserve
baseline exports and sediment response.

### How the same three mixed plans respond

For `mixed_300`, the four cases share plan hashes, prices and evaluation
seeds. Each target count requires both nutrients. The last column tests
the average of two failure repeats for each plan, map and response profile.

| Case | Mean TN avoided, kg/yr | Mean TP avoided, kg/yr | Both targets | Both within $600,000 | Both after averaging repeats |
|---|---:|---:|---:|---:|---:|
| Cultivated reference case | 30,747 | 1,410 | 0/24 | 0/24 | 0/12 |
| Fixed rates with the same means | 28,837 | 1,094 | 0/24 | 0/24 | 0/12 |
| Historical curves on these units | 42,431 | 3,071 | 13/24 | 7/24 | 6/12 |
| No deep TN or TP credit | 22,253 | 1,277 | 0/24 | 0/24 | 0/12 |

The two sampled maps average 1.82 and 1.57 kg TP/ha/yr over the modeled
area, both above the assumed mean of 1.3. This helps explain why the
reference and fixed cases differ. More failure draws cannot substitute
for more maps. Removing deep credit lowers avoided mass even though
the target count stays at zero.

### Existing practice and enrollment

The land command also prepares an optional [eligibility comparison](../data/watershed/readme.md#existing-use-on-the-cultivated-footprint).
Reuse `mixed_300` for the first row. Each remaining row uses three new
plans and 24 annual outcomes (48 additional evaluations).

```bash
basin-bmp-run outputs/ef3_inputs/study_access.yaml outputs/ef3_access
basin-bmp-report outputs/ef3_access
```

| New practice screen | Eligible units for 329 / 340 / 590 | Mean practice-hectares | Mean gross cost | Mean TN avoided, kg/yr | Mean TP avoided, kg/yr |
|---|---|---:|---:|---:|---:|
| Current crop screen alone | 2,428 / 2,428 / 2,428 | 5,280.31 | $589,181 | 30,747 | 1,410 |
| `after_prior` with county proxies for 329 and 340 | 953 / 2,267 / 2,428 | 5,129.05 | $658,782 | 37,553 | 1,423 |
| `prior_590` with another hypothetical exclusion for 590 | 953 / 2,267 / 1,215 | 4,754.56 | $691,539 | 31,740 | 1,412 |

All six restricted plans exceeded $600,000 and none met both nutrient
targets. At 300 placements, restricting offers changes the land and
practice mix. Cost can rise even as treated area falls. These screens
leave baseline rates unchanged. A local comparison would need records
of prior practices and loading rates that reflect them.

## Historical whole-host EF-3 and the EF-2 subset

The [historical comparison](study_combined.yaml) restores whole-parcel
billing, the original curves and exclusions of IDs 1 and 3. Comparing
it with cultivated EF-3 changes more than treatment area alone.

```bash
basin-bmp-run examples/east_fork/watershed/study_combined.yaml outputs/east_fork/watershed_combined
basin-bmp-report outputs/east_fork/watershed_combined
python -m examples.east_fork.tools.comparisons attainment outputs/east_fork/watershed_combined/runs/mixed_300 --inventory 1
```

EF-2 is `mixed_300` inventory 1 (`realization_id = 1`). The $662,959.62
plan exceeded the cap. Six of eight outcomes and three of four
conditional means met both nutrient targets. Use inventory 1’s retained
placement effects to reconstruct its individual path. The plots cover
the full strategy.

Omit `--inventory 1` for all 24 outcomes. Nine of the 12 conditional means
met both targets. The following counts use individual outcomes.

| Strategy | Mean gross cost | Mean TN avoided (kg/yr) | Mean TP avoided (kg/yr) | Both targets | Both within budget |
|---|---:|---:|---:|---:|---:|
| `mixed_100` | $210,634 | 16,196 | 1,246 | 0/24 | 0/24 |
| `mixed_300` | $689,074 | 50,413 | 3,747 | 19/24 | 0/24 |
| `cover_300` | $1,201,226 | 72,483 | 4,070 | 24/24 | 0/24 |

### Change the budget using the same outcomes

The [alternate analysis](analysis_700k.yaml) tests a $700,000 cap without
regenerating plans. It expects the completed historical EF-3 directory shown above.
If you chose a different destination, update the three `results_dir` paths
relative to the analysis YAML.

```bash
basin-bmp-analyze examples/east_fork/watershed/analysis_700k.yaml outputs/east_fork/watershed_700k/decision_report.json
```

Two of the three `mixed_300` plans now fit. They account for 16 evaluations.
Of those, 12 meet both targets. All 24 scientific responses stay the same.

## EF-1 · Change implementation

```bash
basin-bmp-run examples/east_fork/watershed/study_implementation.yaml outputs/east_fork/watershed_implementation
basin-bmp-report outputs/east_fork/watershed_implementation
```

EF-1 fixes scientific inputs for 15 evaluations. The first three programs
reuse the historical EF-3 selection rules and nine plans. Compare
`mixed_300`, `after_prior` and `participants` to see how excluding prior
users and then limiting participation changes placement.

A 10% rate increase leaves fixed-count plans intact. After running EF-1
and cultivated EF-3, reprice their saved plans from the repository root.

```python
from pathlib import Path
from basin_bmp_sim.outputs.retained_evaluations import load_retained_stream_results
from examples.east_fork.tools.rates import watershed_gross_costs

for case in ("watershed_implementation", "watershed_cultivated"):
    run = Path("outputs/east_fork", case, "runs/mixed_300")
    plans = load_retained_stream_results(run).inventories
    print(case, watershed_gross_costs(plans))
```

Each pair gives original and repriced gross costs in USD. The calculation
raises rates before rounding each placement to cents. Mean whole-parcel
cost rises from $689,074 to $757,981. Mean cultivated cost rises from
$589,181 to $648,099, reducing affordable plans from two to zero.
Pollutant outcomes stay fixed. If price affects enrollment, regenerate
plans as in the [Fivemile payment study](../fivemile/costs/programs.md).

EF-1 [fixes efficiencies and field rates](../statistical/deterministic/formulation.yaml)
at reference values. Historical EF-3 uses higher mean rates, so a direct
comparison cannot isolate variability. Use the matched checks above.
The [summary preview](readme.md) varies rates and responses between
repeats.

## EF-4 · Hold the cover crop plan fixed

```bash
basin-bmp-run examples/east_fork/science/balance/study.yaml outputs/east_fork/science_balance_study
basin-bmp-report --diagnostics outputs/east_fork/science_balance_study
basin-bmp-run examples/east_fork/watershed/study_plet.yaml outputs/east_fork/watershed_plet
basin-bmp-report --diagnostics outputs/east_fork/watershed_plet
basin-bmp-run examples/east_fork/watershed/study_delivery.yaml outputs/east_fork/watershed_delivery
basin-bmp-report --diagnostics outputs/east_fork/watershed_delivery
```

Each study generates inventory 1 from the same [20-placement strategy](../statistical/deterministic/strategies/cover_20.yaml).
Reuse the statistical control if already completed. The inventory costs
$81,460.17 in every case. Compare the two unit-delivery cases first. Their
difference includes model-specific inputs and equations. Then compare
the two PLET/RUSLE cases. Only the latter pair isolates the internal
erosion delivery assumption. TSS avoided falls from 291,387 to 39,305
kg/yr. Use `report/diagnostics/index.json` and the [independent balance](../delivery.md#deterministic-checks)
to trace the difference. These alternatives carry no assigned probabilities.
