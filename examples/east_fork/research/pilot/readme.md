# How much does the choice of fields change the result?

Start with the [nine equal-budget programs](../../equal_budget/readme.md)
to run a study directly. The [funding comparison](../../science/economics.md)
extends the design to 24 alternatives and three payment schedules.
Use the pilot below to replay the same framework-generated inventories
across eight scientific studies.

Compare additional no-till (329), cover crops (340) and nutrient management
(590) in Fivemile Creek. Start with the same cropped units to isolate
practice choice. Then allow each practice to reach as many whole units
as the same public budget buys. The [historical review](../demonstration/readme.md)
documents the earlier combined presentation. For new runs use the
framework reports and the tables below.

Run from the repository root after installation. The first command
prepares the seed-901 design. Run every row of `studies.csv` before
collecting the paired results. The [workflows](../workflows.md) also
show a smaller seed-12701 replay with two inventories and two load maps.

```powershell
$root = "outputs/east_fork_pilot"
python -m examples.east_fork.tools.cases pilot $root
if ($LASTEXITCODE) { throw "Pilot preparation failed" }
Import-Csv "$root/studies.csv" | ForEach-Object {
    basin-bmp-run "$root/$($_.study)" "$root/$($_.output)"
    if ($LASTEXITCODE) { throw "Study failed $($_.study)" }
}
python -m examples.east_fork.tools.cases pilot $root --collect
```

The [input builder](../../tools/cases.py) writes study, evaluation and model
configurations to `inputs/`. All eight main studies read the **same**
saved physical inventories. The other seven studies check susceptibility
and field diagnostics. The packaged statistical annual evaluator
produces every baseline and scenario value, including the signed change.
Each study measures crop-source mass in kg/yr with unit delivery.
Crop fragments have no upstream links, animal operations or downstream
routing.

## Choose prices and limits

Set prices and limits when preparing each pilot. The first command
makes the defaults explicit. The second applies historical statewide
payments to the current enrollment method at the same limits.

```bash
python -m examples.east_fork.tools.cases pilot outputs/county --payment-schedule county_standard --nutrient-scenario 370 --public-budget-usd 87990 --area-limit-acres 1400
python -m examples.east_fork.tools.cases pilot outputs/statewide --payment-schedule statewide_standard
```

- `--payment-schedule` selects Brown and Clermont standard rates
  (`county_standard`), historically underserved rates (`county_hu`)
  or the historical Ohio comparison (`statewide_standard`).
- `--nutrient-scenario` defaults to synthetic fertilizer only (`370`).
  With either county schedule, use `369` to test the cost of managing
  synthetic fertilizer and manure. The model keeps the same manure
  representation, field loads and treatment responses.
- `--public-budget-usd` sets the budget and prior-use cap.
  `--area-limit-acres` sets the matched-land limit independently.
  Changing rates or acreage leaves the dollar cap unchanged.

For a paired comparison of six funding cases, see
[repricing and re-enrollment](../../science/economics.md). The
[earlier funding results](../demonstration/funding.md) describe their
own saved inventory cohort.

Use a new directory for each schedule. Keep the seed, design dimensions
and limits fixed to isolate pricing. Check `pricing` in `design.json`,
then compare field IDs, spending and avoided mass. Matched land should
stay fixed. Budget enrollment can change when a whole unit no longer fits.

## How to inspect and rerun an experiment

These commands replay selected studies from the completed pilot. Use
fresh output directories. For the existing fixed study, running
`basin-bmp-report outputs/east_fork_pilot/fixed` alone produces a
report without repeating the annual evaluations.

```bash
basin-bmp-run outputs/east_fork_pilot/inputs/study_fixed.yaml outputs/fivemile_fixed
basin-bmp-report outputs/fivemile_fixed
basin-bmp-run outputs/east_fork_pilot/inputs/study_loads.yaml outputs/fivemile_loads
basin-bmp-run outputs/east_fork_pilot/inputs/study_stochastic.yaml outputs/fivemile_stochastic
```

Keep the whole `inputs/` tree together. Each strategy uses an
[`inventory_source`](../../../../docs/study_execution.md#reuse-identical-inventories)
with a completed manifest and one JSON file per plan. In
`inputs/inventories/<program>/run_manifest.json`, inspect `enrollment`
for the rule, prices and hashes of the `generation/<id>.yaml` settings.
Counts and prior-use eligibility can vary by inventory ID.
Replay the entire source to preserve all of the
original field IDs, placement order and payments. For a new physical
draw, rerun the pilot with a fresh seed and output directory.
The [waterway studies](../../science/waterway/readme.md) use separate
installations. In a new waterway experiment, the single-site inventory
is under `waterway/inputs/inventory/` in that experiment's directory.

To regenerate each physical draw in memory, compare it to the saved
record and index the completed studies, follow the
[reproduction guide](../workflows.md).

To isolate a response assumption, copy the input tree, edit only the
corresponding efficiency CSV and run its study again. To investigate a
different loading assumption, edit the scientific formulation or its
load table in a separate scientific parcel package. Preserve the physical
parcel package used for inventory generation. Verify a common comparison
grid, source assumptions and spatial support before pooling results.

## D24 and D26 · How a plan is built

The [land screen](land.md) supplies 309 candidate units covering
3,635.75 ha, including 399.44 ha of mapped drainage overlap. A unit is
the retained portion of a parent parcel in this HUC. It receives a
single practice on its full retained area. Assuming all three practices
are possible everywhere keeps a common comparison pool. Verify previous
management and agronomic suitability before applying the results.

The [Fivemile plan](../../evidence/readme.md#d03--which-acreage-belongs-in-the-comparison)
(S01, Project 1a) models 1,400 acres and describes a different priority
area of about 1,363 acres. We borrow the modeled area as a scale. This
experiment neither identifies its priority polygons nor reproduces SWAT.

- **Matched** starts with the framework's full field order for the draw
  and rule. Count the whole fields up to the first one that would exceed
  1,400 acres (566.56 ha) by default. The generator runs again with that
  placement limit for all three practices. Check identical ordered IDs
  within each draw and rule. There is no dollar cap on matched land.
- **Budget** keeps the historical hypothetical $87,990 cap by default.
  Its original basis was 1,400 acres × $62.85/ac for statewide basic cover.
  To test 1,400 acres × $65.91/ac at the county standard rate, set
  `--public-budget-usd 92274` in a separate run. Each practice draws
  from its own copy of the cap at its own rate.
  Stop before the first unaffordable unit. Smaller units later
  in the order cannot jump the queue. The resulting unspent balance
  explains why actual spending varies.
- **Prior** restricts eligibility before sampling. The framework draws
  among eligible units under the same dollar cap. The excluded fields
  remain in the scientific baseline. Divide cover crop or no-till acres
  by the sum of reported tillage acres across six counties (S15, 2022
  Census, [county inputs](../../landscape/county_practices.csv)). Give
  each unit an independent exclusion probability of 7.00% or 59.81%,
  respectively. This recovers the proxy area fraction in expectation
  under independence from size. The controls do not establish local
  practice prevalence or spatial clustering. Keep the two masks separate.
  There is no comparable nutrient management proxy here.

Use [Ohio payment and resource costs](../../practices/costs.md) (S45–S46).
For each placement, round the gross benchmark and public payment
separately to cents. In `plans.csv.gz`, `benchmark_residual_usd` equals
`gross_usd` less `public_usd`. The `stress_benchmark_residual_usd` column
raises gross rates 10% with payments and enrollment unchanged. These
figures cover one implementation. The model leaves `net_farm_usd` blank
because farm expenses, yield changes and savings are unknown.

### Why three offer rules?

[Martin et al. (2021), Table 1, scenarios 14–16](https://scavia.seas.umich.edu/wp-content/uploads/2020/12/Martin-et-al-2020.pdf#page=4)
(S55) illustrate separate questions about placement and likely adoption
in the Maumee. The Fivemile rules are design choices. Uniform offers give
each parent the same initial chance. Area weights give each crop hectare
equal influence on the first offer. Drainage weights average the unit's
share of total crop area and its share of total mapped tile overlap.
An equal blend provides a midpoint between two screens while keeping
units with no mapped tile eligible. It has no fitted participation meaning.

The framework's [BMPStrategy](../../../../docs/standalone_generation.md#selection-designs-and-stopping)
samples without replacement, renormalizing weights over the remaining
eligible fields. Each practice uses the same physical seed for a given
rule and inventory ID. Verify the order when comparing plans. Changing
eligibility can change the order even with the same seed. Inspect
`orders.csv.gz` for unrestricted orders and `plans.csv.gz` for actual
placements. A proposal weight alone cannot predict inclusion under a cap.

The [archived comparison](../demonstration/archive_check.md) used common
field priorities across rules and skipped prior users in an existing
order. New field sets and rankings can differ. Use the original saved
inventories for exact historical replay and keep the estimates separate.

## D25 and D30 · Which quantities vary together?

Each main study uses the same 24 strategies. Each offer rule supplies
three matched plans, three budget plans and two prior-use alternatives
per inventory. Enrollment and prices are determined before the model
samples a field map. The planner has no access to the simulated rates.

| Study | Field rates | Practice effects and failures |
|---|---|---|
| `fixed` | Every field has 25 TN, 1.3 TP and 250 TSS kg/ha/yr | Nominal signed fractions, no failures |
| `loads` | One rate per field and pollutant on each map | Same as `fixed` |
| `stochastic` | The same maps as `loads` | Shared effect profiles and failure probabilities with placement-level outcomes |

The [loading-rate preparation](../../tools/delivery.py) starts
from the [statistical controls](../../statistical/stochastic/formulation.yaml).
The piecewise-linear loading quantiles have means 34.5, 2.8325 and 508.75
kg/ha/yr. Multiply each knot by the corresponding fixed rate divided by
that curve's mean. This preserves relative spread and matches expected
rates. **Actual totals can differ between maps.** These distributions
are illustrative. The [source assessment](../../sources/readme.md)
describes their limits.

A [landscape seed](../../../../docs/bundled_models/persistent_landscapes.md)
identifies one possible pattern of long-term field exports. Independent
draws for individual fields and pollutants give neighboring fields the
same distribution but potentially very different rates. A field keeps its
rate across all plans, response settings and replicates on that map.
The three reference studies divide TN and TP into 30% surface, 40%
shallow and 30% deep mass. TSS always stays on the surface.
Drainage weights affect offers only. None of the cases simulates calendar
years or estimates local correlations.

The stochastic study [crosses](../../../../docs/crossed_parameters.md) every
map with the same set of response draws. Each draw includes a practice
effect profile shared across installations and one failure probability
drawn uniformly from 0.05 to 0.25. The largest symmetric uniform interval
inside each signed effect range preserves the nominal mean. If either
bound equals that mean, the effect stays fixed. A failed placement retains
25% of its signed response. This assumes success-conditional effects.
Check [observations](../../practices/field_evidence.md) and [performance
assumptions](../../practices/stacks.md) for embedded failures before reuse.

## Can pathway shares reverse a ranking?

The five sensitivity studies reuse all 24 strategies with the same costs,
nominal effects and no failures. Each plan sees every landscape seed once.

| Case | Rate source | TN and TP pathway allocation |
|---|---|---|
| `paths_uniform` | Uniform as in `fixed` | Wide, concentration 8 |
| `paths_narrow` | Independent as in `loads` | Narrow, concentration 80 |
| `paths_wide` | Independent as in `loads` | Wide, concentration 8 |
| `neighborhood` | Partial sharing within 1 km cells | Fixed |
| `regional` | One common draw per pollutant | Fixed |

**Pathways.** Use the [packaged statistical split](../../../../docs/bundled_models/pathway_uncertainty.md).
For each unit and nutrient draw the surface fraction with mean 0.30 and
the shallow fraction of the remainder with mean 4/7. The two independent
beta draws preserve expected shares of 0.30, 0.40 and 0.30. Each uses the
listed concentration. The surface standard deviations are about 5.1 and
15.3 percentage points for 80 and 8. These illustrative widths give a
threefold difference in spread. See the [pathway evidence](../../transport/readme.md)
for the limits of interpreting field drainage data as pollutant mass.
Every pathway test keeps the corresponding field total intact. At a common
seed, the two wide cases use identical splits with different loading rates.

**Check the switch.** In the nominal statistical table, cover crops (340)
remove 0.05 more of both surface and shallow TN than nutrient management
(590), and 0.10 less of deep TN. Let M be total enrolled TN and D its deep
component, both in kg/yr. On the same land the expected contrast is
`0.05 × M − 0.15 × D`. The [audit](../../tools/responses.py)
checks this identity against the paired annual model outputs. It uses
the actual reductions to designate the winner. At D/M = 1/3 the practices
tie. The ratio is undefined when M = 0. This result assumes unit delivery,
nominal effects and no additional exposure adjustment. It does not apply
to different acreage under the budget cap or to uncertain performance.

**Spatial dependence.** Compare `loads` with [neighborhood and regional
sharing](neighborhoods.md) at fixed pathway shares. Inspect the cover
crop comparison between `drainage/budget/340` and `area/budget/340` in
`paired.csv`. A positive difference favors using the drainage screen.
The placement decision always precedes the simulated map. Inspect both
the total mass and the enrolled mass before attributing a difference to
redistribution alone.

For each sensitivity, `paired.csv` reports the reference case, the mean
shift in the signed left-minus-right contrast and the number of strictly
opposite winners (`strict_reversals`) across the `n` paired outcomes.
A tie in either case does not count as a reversal. The uniform reference
repeats across maps. For the spatial cases the seed pairs the experiments
but their field masses can differ. These counts describe this grid only.

**Audit and replay.** The five `audit_*` studies enable field diagnostics
for the same uniform-offer, matched cover crop plans. They check map
persistence, physical identity, prices, seeds and agreement with the
original exports. Retaining a single strategy's maps keeps the other
23 strategies' records small. For an independent rerun from the project
root, use the generated study under the pilot output directory.

```bash
basin-bmp-run outputs/east_fork_pilot/inputs/study_paths_wide.yaml outputs/replay_paths_wide
```

## How much mass can a practice affect?

Three separate [exposure experiments](../../../../docs/bundled_models/bmp_exposure.md)
hold design and costs fixed and disable placement failures. They ask
different questions. A fertilizer change can leave legacy phosphorus
unaffected. Flow can carry sediment around a waterway. A low field rate
can limit the benefit in either case, even at full exposure.

### Nutrient management and shallow phosphorus

Start with `uniform_matched_590` from `loads`. For each plan and map,
compare its nominal shallow TP credit with two alternatives in
`inputs/study_half.yaml` and `inputs/study_susceptible.yaml`. Assume a
change in fertilizer timing affects only the susceptible share of shallow
TP. Keep all other coefficients fixed. Use the same numerical 25% effect
**conditional on that share** in the two alternatives. This hypothetical
effect isolates the denominator change. The unmodified `loads` control
makes no additional exposure adjustment. Zero susceptible shallow TP
still allows credit on surface and deep pathways.

[Osterholz et al. (2024)](https://doi.org/10.1002/jeq2.20549) (S21)
distinguish new and legacy phosphorus in tile losses. Their estimated
mean contribution from recent applications was about 5% of annual tile TP.
See the [separate evidence-based scale check](../../practices/readme.md#when-could-phosphorus-increase).
Here 50% is a deliberately large midpoint for testing model sensitivity.
The field data establish neither this fraction nor a 25% conditional
reduction in Fivemile. Shallow flow can also include water outside mapped
tiles. Applying an extra susceptible fraction to a measured net effect
could count the same limitation twice.

### Surface sediment and a grassed waterway

[NRCS CPS 412 (September 2020), p. 3](https://www.nrcs.usda.gov/sites/default/files/2022-09/Grassed_Waterway_412_CPS_9_2020.pdf#page=3)
describes how rows parallel to a waterway can concentrate flow along
its edges. The [waterway experiment](../../tools/contact.py)
uses one median-area crop unit (parent 1553) to avoid picking a site by
its simulated response. Its actual suitability and flow paths are unknown.

Use the [deterministic design](../../../../docs/standalone_generation.md#selection-designs-and-stopping)
with a width of 35 ft and length equal to one quarter of the unit perimeter.
Multiply length by average top width and charge the [FY 2025 waterway
price](../../practices/structural_costs.md) of $3,944.73 per installed acre
without checks. The 0.9171 ac footprint costs $3,617.62. Separately, assign
one quarter of the unit's surface TSS mass to the design using a fixed
rate of 250 kg/ha/yr. Assume 40% removal of **contacting mass** as an
arithmetic check. Full contact then removes 10% of the unit's TSS.
Bypassed mass stays in the residual. This example assigns no sediment
credit from a filter strip and predicts no flow paths.

### Which fractions vary?

| Exposure assumption | Shallow TP susceptibility | TSS contact | Expected fraction |
|---|---|---|---:|
| None or full | — | `none`, `full` | 0 or 1 |
| Fixed midpoint | `half` | `half` | 0.50 |
| Positive beta fraction | — | `beta` | 0.50 |
| Zero with probability 0.20, otherwise beta with mean 0.625 | `susceptible` | `mixture` | 0.50 |

Each beta distribution has concentration 12, a common illustrative
spread setting. The last case has mean 0.80 × 0.625 = 0.50. The last
three rows hold the expected fraction fixed while changing variability
and the possibility of zero exposure. A field keeps its sampled susceptibility
on the same map. A new landscape seed resamples waterway contact in the
variable cases, keeping the sediment supply fixed. A small set of maps
can miss the zero event entirely. For a mass-weighted fraction, divide
total exposed mass by total design mass within a case. Leave it undefined
at zero design mass. The probabilities describe scenarios only.

At default size, the two extra nutrient management studies add 64
evaluations (two studies × eight plans × four maps). Separately,
the [waterway workflow](../workflows.md) prepares five contact cases
with 20 evaluations (five studies × four maps) under `waterway/`.
The [load and contact study](load_contact.md) under `load_contact/` holds
installations and the distribution of contact fractions fixed while varying
which sites receive the most sediment contact. Its 12 evaluations keep
the same mean contact across installations and vary contact weighted by
incoming mass.

## D27 and D31 · Interpreting the output

Positive avoided mass equals baseline minus scenario. The framework
stores change as scenario minus baseline. The
[report tables](../../tools/responses.py) reverse
that sign and summarize retained records. Percentiles describe the observed
grid. See [precision and variance](precision.md) before interpreting small
differences or uncommon outcomes.

| Output | Interpretation |
|---|---|
| `design.json`, `inputs/`, `studies.csv` | Design dimensions, seed, limits, inputs, saved physical plans and all 15 study paths |
| `fixed/`, `loads/`, `stochastic/` | Standard completed studies with detailed inventory and scalar results |
| `fields.gpkg`, `fields.csv`, `prior_use.csv` | Screened crop units, drainage overlap, payment components and prior-use proxies |
| `plans.csv.gz`, `orders.csv.gz`, `inclusion.csv` | Booked plans, unrestricted orders with eligible IDs, and inclusion frequency by program |
| `evaluations.csv` | Baseline, scenario, avoided mass, seeds and physical inventory digest for each draw and pollutant |
| `summary.csv` | 576 strategy summaries, including the mean, percentiles, attainment and frequency of increased export |
| `paired.csv` | 1,008 matched comparisons. Subtract right from left for each draw before summarizing. Win and tie use a tolerance of 1e-9 kg/yr. |
| `variance.csv` | Four framework variance components for each strategy, study and pollutant. Shares are undefined at zero variance. |
| `crossed_variance.csv` | Eight components and within-map placement spread for multi-map studies |
| `background_pathways.csv.gz` | One copy of the model's pre-treatment field rates and masses by map, pollutant and pathway |
| `enrolled_loads.csv` | Untreated mass by pathway on the selected units for every plan and map in `loads` and `stochastic`. Match on rule, limit, CPS, inventory, landscape and pollutant. |
| `inputs/neighborhoods.csv` | Projected crop centroids and grid assignments made before sampling |
| `sensitivity_pathways.csv.gz` | Per-field diagnostics from each of the five sensitivity studies |
| `sensitivity_enrolled.csv.gz` | Mass by pathway on selected land for those five cases and the independent `loads` control |
| `tn_threshold.csv` | Matched cover crop minus nutrient management in kg TN/yr, deep mass fraction and winning CPS |
| `susceptibility.csv` | Shallow TP exposure and paired reduction results for nutrient management |

In the separate waterway experiment, `waterway/contact.csv` records
surface TSS supply, design, contact, bypass, removal and residual mass
by assumption and map. Use `load_contact/load_contact.csv` and
`load_contact/load_contact_routes.csv` for the 12-site paired totals
and site contributions.

Read seed columns as text or exact unsigned integers. Spreadsheets can
round long IDs and break joins across tables.

The illustrative thresholds are 2,000 TN, 100 TP and 40,000 TSS kg/yr.
Attainment counts evaluations meeting or exceeding the threshold. It
does not establish regulatory compliance or weather-year reliability.
