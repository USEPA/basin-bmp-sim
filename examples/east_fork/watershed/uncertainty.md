# What makes an East Fork BMP plan meet its targets?

## EF-3 · Apply field practices on mapped cultivated ground

Run [the cultivated study](study_cultivated.yaml) from the repository
root after installation. Use a new output directory.

```bash
basin-bmp-run examples/east_fork/watershed/study_cultivated.yaml outputs/east_fork/watershed_cultivated
basin-bmp-report outputs/east_fork/watershed_cultivated
python -m examples.east_fork.tools.comparisons attainment outputs/east_fork/watershed_cultivated/runs/mixed_300
```

**Question.** How much annual mass does each placement program avoid,
and does the complete plan fit $600,000 of gross resource cost for one crop
cycle? Compare 100 with 300 mixed placements and compare 300 mixed with 300
cover crops. The mixed plans offer no-till (329), cover crops (340) and
nutrient management (590). They draw a host uniformly and then an eligible
practice uniformly. Multiple practices on one unit incur separate charges.
Report unique treated hectares separately from the sum across placements.

**Boundary.** [Mapped source units](../data/watershed/readme.md) include
the entire 49,230.36 ha represented by the original parcels. On 2,428
eligible units, practice area and priced area now refer to the same
cultivated footprint. The rest of the represented land still supplies
background loads. Annual exports at outlet 1 assume unit delivery.
Unrepresented loads can cancel from a paired mass difference if they
are unchanged and additive. A percentage calculated here has only the
represented baseline in its denominator. Do not add the separate
[livestock budgets](../livestock/readme.md) without resolving overlap.

**Decision rule.** Count reductions of at least 42,000 kg total nitrogen
(TN) **and** 2,500 kg total phosphorus (TP) per year in the same outcome.
These are illustrative planning thresholds. Suspended solids are reported
separately. For the stricter count also require the completed plan to cost
at most $600,000. The budget does not stop enrollment.

The three `mixed_300` plans average 5,280.31 practice-hectares but only
4,850.10 unique hectares. Their costs are $571,212.46, $604,514.14 and
$591,815.68. Two fit the cap, although the mean alone would hide the
overrun on the second plan. See the [three-program comparison](../studies.md)
for the paired target counts.

**Sample.** Each strategy has three inventories. Each inventory is crossed
with two maps and two response profiles. Two conditional failure repeats
give 24 annual evaluations per strategy and 72 overall. Rates, pathways and
susceptibility persist on a map. Each profile sets common practice
efficiencies and a failure probability. The repeated failures share those
inputs. Neither the 24 outcomes nor the 12 means over repeats are
independent weather years. Use the command above to see both counts.

### Read the report

Open `report/decision_report.json` under the run directory.

- Under `metrics` → `TN_export` → `1` → `change`, negate the mean of
  scenario minus baseline to get TN avoided. Reverse and negate interval
  endpoints. Read TP and suspended solids the same way.
- Under `decisions`, compare `all_targets` with
  `joint_budget_all_targets`. Check nonpositive benefits before reading
  `cost_effectiveness`. The budget plot uses ordered prefixes. A partial
  plan can fit when the full plan exceeds the cap.
- Under `uncertainty_metrics` → `TN_export` → `1` → `change` →
  `crossed_factor_variance`, inspect the [eight components](../../../docs/crossed_factor_analysis.md).
  A map effect includes several processes. Response effects combine
  efficiency and failure probability. Shares depend on these ranges and draws.
- Use `report/figures/plot_index.json` for plots. To increase precision,
  use [paired independent blocks](../../../docs/independent_replications.md)
  with fresh crossed landscape seeds. Estimate Monte Carlo standard error
  from independent block differences before increasing replicates. Prioritize
  maps when spatial variation dominates, responses when uncertain effects
  dominate, and repeats when conditional failure dominates.

### Matched checks on physical and scientific assumptions

The field curves now have means of 25 TN, 1.3 TP and 250 suspended
solids in kg/ha/yr, matching the fixed controls and Fivemile. This is an
explicit comparison convention. The three rates still need local evidence.
The main case retains the example’s illustrative practice response ranges. In particular,
shallow TP susceptibility for 590 and deep response are separate assumptions.
A change in fertilizer placement may affect recently applied P but leave
legacy deep losses largely unchanged. See the [response evidence](../empirical/response/readme.md). A long-term soil management change
could affect more of the profile. Test the horizon and mechanism before
crediting the deep component.

Prepare three optional scientific checks from the same inputs. Each adds
72 evaluations. The generator uses the bundled mask and standard model
configuration. Only the framework evaluates the plans.

```bash
python -m examples.east_fork.tools.land --watershed outputs/ef3_inputs
basin-bmp-run outputs/ef3_inputs/study_fixed.yaml outputs/ef3_fixed
basin-bmp-report outputs/ef3_fixed
basin-bmp-run outputs/ef3_inputs/study_historical_rates.yaml outputs/ef3_historical_rates
basin-bmp-report outputs/ef3_historical_rates
basin-bmp-run outputs/ef3_inputs/study_no_deep.yaml outputs/ef3_no_deep
basin-bmp-report outputs/ef3_no_deep
```

- **Fixed rates** hold marginal means constant while removing field-rate
  variability. Pathway shares, susceptibility, efficiency and failure still vary.
- **Historical rates** use the old stochastic curves on the same crop
  units. The medians match the fixed values, while the means rise to
  34.5, 2.8325 and 508.75. This changes both mean and spread.
- **No deep nutrient credit** sets the susceptibility of deep TN and
  TP to zero for all three practices. It leaves the deep mass at baseline
  and preserves the response draws. This is a sensitivity bound.
- **Pairing check.** The generated `study_cultivated.yaml` rebuilds the lead
  case. Avoid rerunning it if the shipped and rebuilt inventory hashes
  already match. Otherwise run the regenerated lead case for a consistent
  comparison. Match by strategy, original inventory ID, parameter set and
  repeat. Check evaluation seed, inventory hash and price before comparing.
  The no-deep case must also preserve baseline exports and sediment response.

### How the same three mixed plans respond

For `mixed_300` the plan hashes, prices and evaluation seeds match across
the four cases. TN and TP columns give annual mass avoided in kg/yr.
A hit requires **both** nutrients. The final column applies the two
thresholds after averaging the two failure repeats in each cell.

| Case | Mean TN | Mean TP | Hits | Hits within $600,000 | Mean hits |
|---|---:|---:|---:|---:|---:|
| Cultivated lead case | 30,747 | 1,410 | 0/24 | 0/24 | 0/12 |
| Fixed rates with the same means | 28,837 | 1,094 | 0/24 | 0/24 | 0/12 |
| Historical curves on these units | 42,431 | 3,071 | 13/24 | 7/24 | 6/12 |
| No deep TN or TP credit | 22,253 | 1,277 | 0/24 | 0/24 | 0/12 |

Holding the physical plans constant, restoring the historical curves
changes the affordability-and-benefit count from zero to seven. In the
cultivated lead case the two sampled maps average 1.82 and 1.57 kg TP/ha/yr
over the represented source area. Both exceed the input mean of 1.3.
This small sample can therefore differ from the fixed case even when
the marginal means agree. Repeating failure draws cannot provide new maps.
Removing deep credit reduces the estimated benefit even where the binary
target count is already zero.

### Existing practice and enrollment

The same preparation command also creates an optional 48-evaluation
[eligibility comparison](../data/watershed/readme.md#existing-use-on-the-cultivated-footprint).
Reuse the primary `mixed_300` outcomes for the first row.
Each of the other two rows has three newly drawn plans under the same
scientific design. Each mean reduction averages 24 annual outcomes.

```bash
basin-bmp-run outputs/ef3_inputs/study_access.yaml outputs/ef3_access
basin-bmp-report outputs/ef3_access
```

| New practice screen | Eligible units for 329 / 340 / 590 | Mean practice-hectares | Mean gross cost | Mean TN avoided, kg/yr | Mean TP avoided, kg/yr |
|---|---|---:|---:|---:|---:|
| Current crop screen alone | 2,428 / 2,428 / 2,428 | 5,280.31 | $589,181 | 30,747 | 1,410 |
| `after_prior` with county proxies for 329 and 340 | 953 / 2,267 / 2,428 | 5,129.05 | $658,782 | 37,553 | 1,423 |
| `prior_590` with another hypothetical exclusion for 590 | 953 / 2,267 / 1,215 | 4,754.56 | $691,539 | 31,740 | 1,412 |

Neither restricted program met both nutrient targets in any evaluation.
All six restricted plans exceeded $600,000. Holding the number of
placements fixed allows changes in both practice
mix and land selected. The gross cost can increase as treated area falls.
These scenarios restrict new offers. They assume no change to baseline
rates due to the hypothesized prior practices. A local application would
need current management records and rates consistent with that management.

## Historical whole-host EF-3 and the EF-2 subset

For reproducibility the [whole-host study](study_combined.yaml) retains
the original curves, full-parcel billing, and fixed exclusions of IDs 1 and 3.
Both the physical and statistical assumptions change relative to the lead
case. Their difference cannot quantify the effect of the footprint alone.

```bash
basin-bmp-run examples/east_fork/watershed/study_combined.yaml outputs/east_fork/watershed_combined
basin-bmp-report outputs/east_fork/watershed_combined
python -m examples.east_fork.tools.comparisons attainment outputs/east_fork/watershed_combined/runs/mixed_300 --inventory 1
```

EF-2 consists of those eight `mixed_300` records with `realization_id = 1`.
The plan costs $662,959.62. Six of eight outcomes and three of four
conditional means clear both nutrient thresholds. None clears the budget.
Use the combined study's trajectory plots for the full strategy. Restrict
its retained placement impacts to inventory 1 for the original plan.
Omit `--inventory 1` to see all 24 outcomes and 12 conditional means.
Nine of the 12 means clear both thresholds. The full historical comparison
gives the following checks.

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

This optional study uses 15 evaluations. The first three strategies use
the same nine inventories as the historical EF-3. For the
additional cases, compare `mixed_300` → `after_prior` → `participants` to
exclude prior users and then restrict the willing hosts. Each restriction
changes the drawing pool. A change in gross rates alone leaves all these
fixed-count plans intact. Use the retained `mixed_300` placements for
the 10% increase. From Python at the repository root, run

```python
from pathlib import Path
from basin_bmp_sim.outputs.retained_evaluations import load_retained_stream_results
from examples.east_fork.tools.rates import watershed_gross_costs

for case in ("watershed_implementation", "watershed_cultivated"):
    run = Path("outputs/east_fork", case, "runs/mixed_300")
    plans = load_retained_stream_results(run).inventories
    print(case, watershed_gross_costs(plans))
```

Each pair gives the original and repriced gross USD totals. Multiply
unit rates before rounding each placement to cents. On the three
whole-host plans the mean rises from $689,074 to $757,981. On the
cultivated plans the mean rises from $589,181 to $648,099. Two plans
fit $600,000 at the original rates and none fits at the higher rates.
Pollutant outcomes are unchanged. If price determines enrollment, regenerate
the plans instead, as in the [Fivemile payment study](../fivemile/costs/programs.md).

The [fixed scientific inputs](../statistical/deterministic/formulation.yaml)
use median field rates and fixed efficiencies. The historical stochastic curves have
different means. Subtracting EF-1 means or variances from EF-3 cannot
isolate scientific uncertainty. Use the matched checks above. The
[summary preview](readme.md) is a separate test of retention with
different assumptions about how often rates and responses change.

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
