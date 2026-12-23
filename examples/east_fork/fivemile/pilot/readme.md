# How much does the choice of fields change the result?

Use this optional pilot to separate the effect of **where a practice goes**
from **how much land the budget buys**. First compare no-till (329),
cover crops (340) and nutrient management (590) on identical land. Then
let each practice enroll whole fields at its own payment rate.

For a shorter run use the [nine equal-budget programs](../../equal_budget/readme.md).
The [funding comparison](../../science/economics.md) covers 24 alternatives
at three rates. To replay plans across scientific assumptions, run the
seed-901 pilot below from the repository root. The
[workflow guide](../../research/workflows.md) also gives a smaller seed-12701 design.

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

The [builder](../../tools/cases.py) writes `inputs/` and `studies.csv`.
Run all 15 studies before collecting. Eight reuse the same physical plans,
two test phosphorus susceptibility and five check field diagnostics.
The annual model reports crop exports in kg/yr with unit delivery.
There are no animal operations or downstream links.

## Choose prices and limits

The first command shows the defaults. The second changes only the
payment schedule.

```bash
python -m examples.east_fork.tools.cases pilot outputs/county --payment-schedule county_standard --nutrient-scenario 370 --public-budget-usd 87990 --area-limit-acres 1400
python -m examples.east_fork.tools.cases pilot outputs/statewide --payment-schedule statewide_standard
```

| Option | Effect |
|---|---|
| `--payment-schedule` | Brown and Clermont standard (`county_standard`), historically underserved (`county_hu`) or Ohio statewide (`statewide_standard`) rates |
| `--nutrient-scenario` | Price synthetic fertilizer alone (`370`) or, with a county schedule, include manure (`369`). Loads and responses stay fixed. |
| `--public-budget-usd` | Cap spending in budget and prior-use cases |
| `--area-limit-acres` | Limit matched land independently of spending |

To isolate [pricing](../costs/funding.md), hold seeds, dimensions and
limits fixed in fresh directories. Check `pricing` in `design.json`.
Compare field IDs, spending and avoided mass. Matched fields should stay
fixed. Budget enrollment can change when the next field no longer fits.

## How to inspect and rerun an experiment

To report a completed study, run `basin-bmp-report outputs/east_fork_pilot/fixed`.
To repeat annual evaluations on the original plans, use new destinations.

```bash
basin-bmp-run outputs/east_fork_pilot/inputs/study_fixed.yaml outputs/fivemile_fixed
basin-bmp-report outputs/fivemile_fixed
basin-bmp-run outputs/east_fork_pilot/inputs/study_loads.yaml outputs/fivemile_loads
basin-bmp-run outputs/east_fork_pilot/inputs/study_stochastic.yaml outputs/fivemile_stochastic
```

Keep `inputs/` together. Each [inventory source](../../../../docs/study_execution.md#reuse-identical-inventories)
stores one JSON per plan. Inspect `enrollment` in
`inputs/inventories/<program>/run_manifest.json` for rules, prices and
hashes of `generation/<id>.yaml`. Counts and eligibility may vary by ID.
Replay the entire source to preserve IDs, order and payments. For a new
draw, prepare a fresh directory with a new seed. See the
[reproduction guide](../../research/workflows.md) to verify regenerated plans.

To test another response, copy the input tree and edit only the relevant
efficiency CSV. For loading changes, edit the formulation or a separate
scientific parcel package. Preserve enrollment inputs and check the grid,
source assumptions and spatial coverage before combining outputs.

## D24 and D26 · How a plan is built

The [land screen](land.md) gives 309 crop units totaling 3,635.75 ha,
including 399.44 ha overlapping mapped drainage. Each unit combines the
retained parts of one parcel and gets one practice over its full area.
Verify actual eligibility and management before local use. The
[Fivemile plan](../../evidence/readme.md#d03--which-acreage-belongs-in-the-comparison)
(S01, Project 1a) supplies the 1,400-acre modeled scale. Its roughly
1,363-acre priority area and SWAT results are separate.

- **Matched.** Count whole fields in order until the next one would exceed
  1,400 acres (566.56 ha). Regenerate all three practices with that count
  and verify identical ordered IDs per rule and draw. No spending cap applies.
- **Budget.** Give each practice $87,990 (1,400 × $62.85/ac for statewide
  basic cover). Stop at the first unaffordable field, leaving any balance
  unspent. For the county equivalent at $65.91/ac, set
  `--public-budget-usd 92274`.
- **Prior.** Exclude units independently before drawing under the same cap.
  Use cover crop or no-till acres divided by reported tillage acres across
  [six counties](../../landscape/county_practices.csv) (S15, 2022 Census).
  Separate masks exclude 7.00% or 59.81% of area in expectation, respectively,
  regardless of unit size. Excluded land still contributes baseline mass.
  These proxies cannot establish local adoption or clustering. No comparable
  proxy exists here for 590.

[Ohio costs](../../practices/costs.md) (S45–S46) cover one implementation.
Round each gross cost and payment to cents per placement. In `plans.csv.gz`,
`benchmark_residual_usd` equals `gross_usd` minus `public_usd`.
`stress_benchmark_residual_usd` increases gross rates 10% at fixed enrollment
and payment. Unknown expenses, yields and savings leave `net_farm_usd` blank.

### Why three offer rules?

[Martin et al. (2021), Table 1, scenarios 14–16](https://scavia.seas.umich.edu/wp-content/uploads/2020/12/Martin-et-al-2020.pdf#page=4)
(S55) distinguish placement and adoption in the Maumee. Here uniform offers
give each field equal initial weight. Area weighting gives each hectare
equal influence. Drainage weighting averages shares of crop area and mapped
tile overlap, keeping units without overlap eligible. None estimates participation.

[BMPStrategy](../../../../docs/standalone_generation.md#selection-designs-and-stopping)
renormalizes weights after each selection without replacement. A common seed
per rule and inventory does not guarantee the same order if eligibility
changes. Compare unrestricted `orders.csv.gz` with actual `plans.csv.gz`.
A starting weight alone cannot predict enrollment under a cap.

## D25 and D30 · Which quantities vary together?

Each of three offer rules generates three matched, three budget and two
prior-use alternatives, giving 24 strategies per main study. Enrollment
and pricing precede sampling of the field map.

| Study | Field rates | Practice effects and failures |
|---|---|---|
| `fixed` | Every field has 25 TN, 1.3 TP and 250 TSS kg/ha/yr | Nominal signed fractions, no failures |
| `loads` | One rate per field and pollutant on each map | Same as `fixed` |
| `stochastic` | The same maps as `loads` | Shared effect profiles and failure probabilities with placement-level outcomes |

The [builder](../../tools/delivery.py) rescales every knot of the
[statistical curves](../../statistical/stochastic/formulation.yaml)
by the fixed rate divided by its original mean (34.5 TN, 2.8325 TP,
508.75 TSS kg/ha/yr). This preserves relative spread while matching
expected rates. Map totals can vary. See [source limits](../../sources/readme.md).

One [landscape seed](../../../../docs/bundled_models/persistent_landscapes.md)
represents a long-term export map. Independent field and pollutant draws
persist across plans, responses and repeats. The three cases above split
nutrients 30% surface, 40% shallow and 30% deep. All sediment stays on the
surface. Drainage weights affect enrollment only. Maps do not represent years.

The stochastic case [crosses](../../../../docs/crossed_parameters.md) maps
with shared practice effects and a uniform 5–25% failure probability.
Effects use the widest symmetric uniform interval around the nominal mean
within signed bounds. A mean at either bound stays fixed. Failure retains
25% of the signed effect. Check [data](../../practices/field_evidence.md)
and [assumptions](../../practices/stacks.md) for failures already included
in measured effects.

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

**Pathways.** The [model](../../../../docs/bundled_models/pathway_uncertainty.md)
draws a surface fraction and a shallow fraction of the remainder independently
per unit and nutrient. Beta means of 0.30 and 4/7 preserve expected shares
of 30%, 40% and 30% and conserve total mass. Concentrations 80 and 8 imply
surface standard deviations of 5.1 and 15.3 percentage points. These widths
are [illustrative](../../transport/readme.md). The wide cases share splits at
each seed.

**Ranking.** On identical land with nominal effects, unit delivery and no
exposure adjustment, cover crops remove 0.05 more of surface and shallow
nitrogen than 590 but 0.10 less of deep nitrogen. With total enrolled mass
M and deep mass D (kg TN/yr), the gap is `0.05 × M − 0.15 × D`. **Cover
crops win below one-third deep mass**, tie at one-third and lose above it.
The ratio requires M > 0. The [audit](../../tools/responses.py) checks this
identity and names the winner from the simulated reductions. Different
acreages or uncertain effects can change the result.

**Spatial dependence.** Compare `loads` with [neighborhood and regional
sharing](land.md#spatial-sharing-among-crop-units). In `paired.csv` a
positive `drainage/budget/340` minus `area/budget/340` gap favors drainage.
Each sensitivity reports the change in the left-minus-right gap from its
reference. `strict_reversals` counts opposite winners among `n` pairs,
excluding ties. The uniform reference repeats across maps. A shared seed
can still yield different regional totals. Check both regional and enrolled
mass before attributing a shift to redistribution.

**Replay.** Five `audit_*` studies retain field diagnostics for uniform,
matched cover crops alone. They check map persistence, plans, prices,
seeds and exports. To repeat the wide case, run

```bash
basin-bmp-run outputs/east_fork_pilot/inputs/study_paths_wide.yaml outputs/replay_paths_wide
```

## How much mass can a practice affect?

The [exposure checks](../../../../docs/bundled_models/bmp_exposure.md)
hold plans and costs fixed and disable failures. Susceptibility measures
how much phosphorus a management change could affect. Contact measures
how much sediment reaches a structure.

### Nutrient management and shallow phosphorus

Compare `uniform_matched_590` in `loads` with `inputs/study_half.yaml`
and `inputs/study_susceptible.yaml`. The control applies 25% removal to all
shallow TP. The alternatives apply 25% only to the share affected by new
fertilizer timing. Surface and deep credits remain even at zero shallow
susceptibility.

[Osterholz et al. (2024)](https://doi.org/10.1002/jeq2.20549) (S21)
attributed about 5% of annual tile TP to recent applications. See the
[scale check](../../practices/readme.md#when-could-phosphorus-increase).
The 50% midpoint and conditional 25% response here are hypothetical.
Shallow flow can extend beyond tiles. Applying susceptibility again to a
net field effect could count the limitation twice.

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

Both beta distributions use concentration 12. The mixture mean is
0.80 × 0.625 = 0.50. The last three rows vary spread at the same mean.
Susceptibility persists within a map. Variable waterway contact changes
with the seed at fixed sediment supply. A small sample can miss all zero
events. Divide exposed by design mass for mass-weighted contact, leaving
the ratio undefined at zero design mass.

The two added 590 studies use 64 evaluations (2 × 8 plans × 4 maps).
Separate [waterway runs](../../research/workflows.md) use 20 (5 × 4 maps)
under `waterway/`. The [12-site comparison](load_contact.md) under
`load_contact/` uses 12 evaluations to vary which sites get high contact
at the same average contact.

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
