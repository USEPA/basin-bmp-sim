# What can East Fork tell us about BMP benefits?

[Four controls](../readme.md#four-original-controls) · [Decision register](decision_register.csv) · [Source guide](source_guide.csv) · [Experiment matrix](experiment_matrix.csv) · [Baseline files](baseline_files.csv)

Use the [input table](#from-evidence-to-inputs) to trace a predicted
benefit to its assumptions. The [decision checklist](interpretation.md)
shows what evidence could change that interpretation.

- The four controls combine 2,563 parcels at outlet 1, cover 38.03% of
  East Fork and omit explicit animal sources. Unchanged additive loads
  cancel in paired reductions. [River totals](../delivery.md) need the full baseline.
- The [Fivemile studies](../science/readme.md) estimate exports from 309
  crop units. The [PLET/RUSLE comparison](../science/transport/readme.md)
  uses ten whole parcels. Compare results within each footprint.

Trace [empirical comparisons](../empirical/evidence.csv) to their
[sources](../empirical/sources.csv) and [reporting boundaries](../empirical/boundaries/readme.md).

## Interpreting the decision register

Filter the register by `topic`. D29–D31 are design choices from
13 December 2026. D01–D28 remain under review. All 31 reviewer and
review-date fields are blank. No agency approval is implied.

**D29 · Long-term average annual benefit.** Subtract treated export
from baseline export (kg/yr) under the same climate and management
baseline. Positive values mean less total nitrogen (TN), total phosphorus
(TP) or total suspended solids (TSS). An empty inventory means no **new**
placements. Verify prior practices and the reference period before
crediting additional work.

Reports count individual target hits. For a long-term target, average
placement outcomes first within each fixed plan, map and response
profile. [EF-10](../fivemile/attainment/readme.md) uses one plan per
strategy per block, so its parameter-set means give these averages.
Annual weather reliability remains open (E8).

**D30 · Separate incomplete knowledge from conditional variation.**
An uncertain regional effect applies to all relevant fields. Drawing
it anew for each field would artificially reduce uncertainty in larger
plans. Record the scope, duration and dependencies of each draw.

| Quantity | Proposed treatment in the primary study | What to check |
|---|---|---|
| Geography, current management, reference climate and strategy constraints | Hold fixed within each comparison. Use named cases for disputed boundaries or time windows. | Verify actual inputs on both sides of every pair. |
| Implementation | Save each inventory with fields, ordered practices, treated areas and costs. Replay it across compatible parameter sets. | Compare physical records. A common seed can select different fields under different eligibility rules. |
| Epistemic uncertainty | Draw an uncertain class mean once per parameter set and share it across relevant fields, inventories and replicates. | Changing the replicate seed must preserve the shared values. Use scenarios when weights lack support. |
| Conditional variability | Draw differences among comparable installations at the relevant field or installation level. Keep persistent differences fixed over the installation lifetime. | Integrate transient establishment events separately. Check that effectiveness estimates do not already include failures. |
| Costs | Reprice the same placements before studying how a binding budget changes enrollment. | Separate regional price conditions from site costs. Keep booked prices fixed across scientific replays. |
| Model structure and mixed evidence | Evaluate each formulation separately. Retain a mixed label when available data combine unknown causes. | Identify unmatched pathways and compare native and harmonized cases. Pooling formulations requires justified weights. |

**D31 · Compare contributions and decisions.** Cross saved inventories
with shared parameter sets and repeat conditional responses within cells.
For each strategy, pollutant and formulation, verify that the inventory,
parameter, interaction and within-cell components sum to the
[finite-grid variance](../../../docs/uncertainty_analysis.md#summaries-and-finite-grid-variance-partition).
Shares are undefined for a constant response. Few repeats leave noise
in cell means.

Set a precision goal for paired differences under each area or cost cap.
Estimate [Monte Carlo error](../research/monte_carlo.md) across independent
blocks. Extra repeats within a cell cannot replace new maps or profiles.

## From evidence to inputs

These [three studies](../studies.md) estimate annual masses under alternative
assumptions. No probabilities are assigned across scenarios. Check
[source codes](source_guide.csv) and [file versions](../empirical/sources.csv)
for provenance. The source years describe inputs. These studies use
annual averages without simulating weather in each source year.

| Decision and evidence | Transformation and units | Distribution and dependence | Confidence and scope |
|---|---|---|---|
| D08 · [Annual NLCD 2024](../data/watershed/readme.md), S29–S30 | Intersect crop-dominant hosts with class 82. Retain at least 900 m² per eligible crop unit. The 2,428 eligible units cover 40,418.22 ha. | Fixed screen. Dissolve pieces by parent. Keep untreated sources in the mass balance. | Mapped cover. Field boundaries, access and adoption are unverified. |
| D08–D09 · [Fivemile crop history](../fivemile/pilot/land.md), S29–S32 | Require mapped cultivation and corn or soybean each year from 2022 through 2024. Count 309 units, 3,635.75 ha. | Same land for all three unrestricted programs. The restricted offer uses 75 units. | Provisional allocation. A shared drainage group cannot establish delivery to a station. |
| D10 · [Annual statistical rates](../data/watershed/readme.md#rates-and-model-scope), no observation period | Scale each quantile by the reference rate divided by the integrated historical mean. Means are 25 TN, 1.3 TP and 250 TSS kg/ha/yr. | Piecewise linear quantiles. Within a map each unit has 0.70 probability of taking the group draw. Groups use HUC and pollutant for the watershed and a [1 km grid](../fivemile/pilot/land.md#spatial-sharing-among-crop-units) for Fivemile. | Comparable assumed means. No local untreated calibration. The historical watershed mean TP was 2.8325 kg/ha/yr. |
| D10 · [MANAGE v6, 1990–2005](../empirical/loads/manage.md), MAN | Average two crop phases at each site, then four sites equally. Managed **surface** means are 11.35 TN and 0.825 TP kg/ha/yr. | Fixed transfer sensitivities. Hold out whole sites when checking transfer. All four come from one study. | Regional evidence on managed rotations. Exclude from untreated all-pathway rate estimates. |
| D11 · [Pathway fractions](../watershed/formulation_cultivated.yaml), S44 | Divide nutrient mass into surface, shallow and deep pathways with expected shares 0.30, 0.40 and 0.30. All TSS is surface. | Split surface first, then the shallow share of the remainder. Both beta concentrations are 8. Fractions sum to one. | Assumed split. The 2017 tile screen has no measured deep loss. Final TMDL §2.4 cautions that tile extent may be high on Clermont soils. |
| D18–D22 · [Practice response](../empirical/response/readme.md), S19–S21 | Apply each signed coefficient to the stated mass. For 590 shallow TP, mean susceptibility is 0.8 × 0.625 = 0.50. Retain 25% of the signed effect on failure. | Susceptibility is zero with probability 0.20 and otherwise follows a beta distribution with concentration 12. Practice effects and uniform 5–25% failure probability are shared by response profile. Failure draws vary by placement. | Conditional crop scenarios. A recent-application share of tile TP cannot identify deep response or legacy-P behavior. |
| D14 · [Regional livestock inputs](../data/livestock/readme.md), PL model 61063 and December 2026 inventory | Select classes by region, multiply stock by 182.5 effective days per head. In L2 collect half and transfer half of collected manure off site. | Fixed midpoint management by region. Uncertain retention, excretion and field loss. Surface export ranges uniformly from 0–10% of applied TN and 0–4% of applied TP. | Workbook census year unknown. Midpoints define a comparison. No verification of exposed lot area or observed head-days. |
| D23 · [FY 2025 costs and payments](../practices/costs.md), S45–S46 | Convert USD/ac to USD/ha by dividing by 0.40468564224. Book cents per placement. Use gross costs in the watershed and public payments for Fivemile. | Fixed schedules for each run. At a binding cap, re-enroll fields under the changed offer. | Published benchmarks. [Historical obligations](../empirical/fivemile/readme.md) test sensitivity. Actual participation and net farm costs remain unknown. |
| D16–D17 · [Monitoring boundaries](../empirical/boundaries/readme.md), OH26 | Compare annual kg avoided at the stated source boundary. Keep daily allocations and grab concentrations in their own units. | Paired baseline and scenario share the same source assumptions. Count each disjoint group once. | Source accounting only. River prediction requires omitted loads, routing, matched periods and independent monitoring. |

## From design questions to results

The [experiment matrix](experiment_matrix.csv) maps E1–E7 to the
questions tested (`study_scope`) and their limits (`interpretation_limit`).
Resolve `run_guides` from `examples/east_fork/` and `result_files` from
each output directory. E8 is future work.

| Question | Where to start | What to verify |
|---|---|---|
| E1 · Can the same plan be evaluated again? | [Six balance cases](../delivery.md) | Check the saved inventory, seed and reporting point. Compare repeated results under the same formulation before changing science. |
| E2 · What changes enrollment? | [Budget](../equal_budget/readme.md) and [matched land and prior use](../equal_budget/enrollment.md) | Compare ordered field IDs, acreage and the stopping reason for each alternative. |
| E3 · How much does treatment cost? | [Program economics](../science/economics.md) and [structural pricing](../practices/structural_costs.md) | Reprice the original fields separately from new enrollment. For structural costs, verify the installed area. |
| E4 · Which loads reach treatment? | [Source studies](../science/sources/readme.md) and [crop controls](../science/controls/readme.md) | Check the modeled domain, each baseline and the conservation of field mass across pathway splits. |
| E5 · How does treatment respond? | [Stacking](../practices/stacks.md), [waterway](../science/waterway/readme.md), [twelve sites](../science/load_contact/readme.md) and [wetland](../science/wetland/readme.md) | Distinguish eligible, contacted, bypassed and removed mass. Read sequence states in treatment order. |
| E6 · What changes across formulations? | [Matched hosts](../science/matched/readme.md) and [transport](../science/transport/readme.md) | Pair physical inventories across studies and read each signed change at the same location. |
| E7 · What affects the choice of practice? | [Four decision cases](../science/readme.md) and [decision metrics](../science/decision_metrics.md) | Inspect crossed variance within blocks and paired differences across independent blocks. |

## What the controls actually vary

The [four study designs](../research/verification.md#published-designs) have seven
strategies and 3,021 evaluations in total. Generation uses base seed 42 and
evaluation uses 901. Deterministic science still permits different placements.
Each pair reports annual export at outlet 1. The stored `change` is scenario
minus baseline, so a benefit of at least 100 kg/yr corresponds to
`change <= -100`.

- In the [large statistical control](../statistical/stochastic/evaluation.yaml)
  the TN threshold is 42,000 kg/yr and the comparison budget is $600,000.
  The other three use 100 kg/yr and $20,000. These are illustrative decision
  thresholds. Check the assessment unit, source allocation, period and
  pollutant basis in S03 before making any policy comparison. The approval
  notice (S04) and `outlet_stats` entries cannot supply that crosswalk.
- Both stochastic controls explicitly draw only the shared failure probability,
  uniformly from 0.05 to 0.25. It overrides the formulation default. Failed
  practices retain 25% of efficiency in statistical and 50% in PLET/RUSLE.
  Conditional variation in loading or response remains mixed. The
  Fivemile decision studies share practice effects through a
  response seed and field rates through a landscape seed.
- The [matched field experiment](../research/verification.md#matched-field-experiment)
  uses 24 common host draws, three single-practice alternatives and six
  scientific cases, or 432 evaluations per revision. It fixes failure at zero.
  The separate [delivery check](../delivery.md#deterministic-checks) reuses
  one 20-placement inventory with scientific seed 1234. Keep the two
  denominators and purposes distinct.

### D04 and D26 · A check on what the thresholds measure

All 21 evaluations in the three small controls met the illustrative TN
target. At these settings the joint outcome depends entirely on cost. The
stochastic PLET/RUSLE study reuses three inventories four times each.
Read these as checks on a particular run, with no inference about annual
reliability or farm participation.

| Control | Placement limit | TN benefit ≥ 100 kg/yr | Also cost ≤ $20,000 |
|---|---:|---:|---:|
| Statistical, deterministic | 10 | 3/3 | 0/3 |
| Statistical, deterministic | 20 | 3/3 | 0/3 |
| PLET/RUSLE, deterministic | 20 | 3/3 | 0/3 |
| PLET/RUSLE, stochastic | 20 | 12/12 | 0/12 |

Use the [three short published controls](../docs/watershed_reference.md#choose-a-study) to check these
counts. To reconstruct the decisions from individual records, stage copies
with detailed retention, then run each row of `studies.csv` using the
[batch instructions](../research/workflows.md). Provide the same subset when
collecting the results.

```bash
python -m examples.east_fork.tools.cases controls ../east_fork_controls --study statistical_deterministic --study plet_rusle_deterministic --study plet_rusle_stochastic
# Run the three studies before collection.
python -m examples.east_fork.tools.cases controls ../east_fork_controls --study statistical_deterministic --study plet_rusle_deterministic --study plet_rusle_stochastic --collect
```

## How evidence changes an interpretation

### D03 · Which acreage belongs in the comparison?

The [Fivemile Creek plan, Project 1a, pp. 4-5 and 4-6](https://dam.assets.ohio.gov/image/upload/epa.ohio.gov/Portals/35/nps/Approved%209-Element%20Plans/FivemileCreek-EastForkLittleMiami.pdf#page=56)
(S01) targets 1,363 acres (552 ha) near upper Fivemile and Pleasant Run
streams over five years. The pilot uses the **modeled** 1,400 acres (567 ha).
Footnote a reports SWAT medians of 4,293 lb TN and 2,767 lb TP per year
(× 0.45359237 gives 1,947 and 1,255 kg/yr). To reconstruct the project,
verify the model boundary, field edges and renewals. Repeated treatment
of the same land adds treated acre-years without adding unique acres.

### D08 and D24 · What does a random placement represent?

The [cultivated study](../watershed/study_cultivated.yaml) intersects
2,435 crop-dominant hosts with Annual NLCD class 82. Seven fall below
900 m² and still contribute loads. The [original controls](../eligibility.md)
exclude parcels 1 and 3, leaving 2,433 eligible whole hosts (48,017.37 ha).
A host's drainage overlap does not measure its cropped share.

The [landscape check](../landscape/readme.md) compares 2024 cultivation,
two crop histories and prior management. Uniform selection gives each
host the same initial chance despite unequal areas. Compare area and
risk weighting under the same cap before inferring participation.

PLET `input_land_cover.notes` assign two barren parcels to pasture and
two woody wetlands to forest for source calculations only.

### D11, D18 and D23 · Can we transfer a cover crop estimate?

The [Ohio program list, p. 1](https://www.nrcs.usda.gov/sites/default/files/2024-12/fy25-eqip-nwqi.pdf)
(S06) includes conservation practices 329, 340 and 590. It establishes program
relevance. [Hanrahan et al. (2021)](https://pubmed.ncbi.nlm.nih.gov/34098350/)
(S19) compared 40 north-central Ohio fields. Annual tile nitrogen loads were
lower and tile phosphorus loads higher in the cover crop group. Check the
drainage pathway, previous management, nutrient form and averaging period
before transferring an effect. A PLET subsurface zero describes an omitted
treatment pathway. In S18, Table 1 (PDF p. 3), the cover crop TP and sediment
entries specify high tillage. The shipped eligibility rules do not check
prior tillage. Check this condition before combining cover crops with no-till.

Here is a reproducible calculation for **statistical background TP only**.
For a fully treated hectare at unit delivery and zero failure, multiply the
fixed [background rate and pathway fractions](../statistical/pathways.md)
by the [CPS 340 removal fractions](../statistical/deterministic/bmp_efficiency.csv).
The result is `1.3 × (0.30 × 0.40 + 0.40 × 0.10 + 0.30 × 0.05) = 0.2275`
kg TP/ha/yr. This checks the arithmetic of the control. Local support for
the fractions remains open.

**Why the baseline matters.** Dividing the S01 projection by the acreage
used in its calculation gives about 2.22 kg TP/ha/yr. That exceeds the
entire 1.30 kg TP/ha/yr statistical background on a hectare. The modeled
project and the one-hectare calculation may have different contributing
areas, starting loads and transport assumptions. Check those differences
and the original SWAT endpoint before deriving any local removal fraction.

For the same hectare, both [fixed](../statistical/deterministic/bmp_cost.csv)
and [stochastic](../statistical/stochastic/bmp_cost.csv) studies use
$83.80/ac divided by 0.40468564224 ha/ac, or about $207.07/ha.

## D10–D15 · Annual source accounting

Compare [background models](../sources/readme.md) before varying management.
Check [omitted sources](../sources/source_scope.csv), overlapping land and
manure already in background rates before combining [livestock](../livestock/readme.md)
with watershed loads.

## D11, D16 and D17 · Where does the reduction occur?

Trace erosion, field export, regional delivery and lake passage in the
[transport comparison](../transport/readme.md). The [monitoring screen](../transport/monitoring.csv)
flags ambiguous stations and data previously used for tuning.

## D18–D23 · What changes when the practice or payer changes?

The [crop comparison](../practices/readme.md) holds land, starting loads and
FY 2025 gross costs fixed. Check [tile nitrate versus TN](../practices/field_evidence.md),
[practice overlap and establishment](../practices/stacks.md) and
[how public payments affect affordable area](../practices/costs.md).

## D24–D27 · How much can we learn from a paired pilot?

The [pilot](../fivemile/pilot/readme.md) saves each `BMPStrategy` inventory
for replay. Count it once when measuring enrollment. The
[paired studies](../science/readme.md) sample fields without replacement
using uniform, area or drainage weights. Drainage affects selection alone.

| Program family | Alternatives | Comparison |
|---|---:|---|
| Equal budget | 9 | Each practice has $87,990. Enrollment stops at the first unaffordable field. |
| Matched land | 9 | Each rule and draw uses the same whole fields for all three practices, up to 1,400 acres. There is no dollar cap. |
| Prior use | 6 | No-till or cover crops on eligible fields under $87,990. The supplied masks vary by block and inventory ID. The baseline retains every field. |

Check `background_pathways` in the [crop controls](../science/controls/readme.md)
for loading, route and spatial effects. The [four decision cases](../science/readme.md#four-paired-decision-cases)
also vary shared responses and placement failures. Only susceptible shallow
TP receives partial-response credit for nutrient management.

At each price, 24 programs × 4 cases × 2 blocks × 2 inventories × 2 maps
× 2 profiles × 2 repeats give 3,072 annual records, each with TN, TP and TSS. The
[three-price comparison](../science/economics.md) runs 3,840 evaluations
and reuses 5,376 matching outcomes. Positive differences in
`report/primary_tp.csv` favor nutrient management over no-till.
Two blocks leave one degree of freedom for the standard error.
S54 and S55 motivate stability and adoption checks. Local rankings
and participation remain uncertain.

## Review and reproduce

For each decision record the source edition and row, comparator, units,
transformation, applicability, uncertainty, alternative and review date.
See [EPA model guidance, section 4.2.3.3](https://www.epa.gov/sites/default/files/2015-04/documents/cred_guidance_0309.pdf#page=39)
(S28). Reserve independent sites or periods before fitting. Share only
aggregated or authorized records.

After [installation](../../../readme.md#install), run from the repository root.

```bash
python -m pytest examples/east_fork/tests/test_controls.py examples/east_fork/tests/test_evidence.py
```

Offline tests check links, control designs, arithmetic and file integrity.
[Control hashes](baseline_files.csv) cover the four packages relative to
`examples/east_fork/`. The [supplementary index](supplementary_inputs.csv)
covers that inventory, evidence, land, transport and costs. SHA-256 uses
LF-normalized text and original binary bytes. Even an equivalent GeoPackage
rebuild can change bytes. Investigate differences and keep alternatives
outside the controls. For reruns see [verification](../research/verification.md).
