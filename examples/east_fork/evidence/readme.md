# What can East Fork tell us about BMP benefits?

[Four controls](../readme.md#four-original-controls) · [Decision register](decision_register.csv) · [Source guide](source_guide.csv) · [Experiment matrix](experiment_matrix.csv) · [Baseline files](baseline_files.csv)

How much does the choice of fields and practices change predicted long-term
benefits? How much depends on what we know about pollutant loads and treatment
effects? A useful comparison also asks whether better information could change
which plan we would choose.

The four original studies are **computational controls**. They represent 2,563
parcels covering 38.03% of the domain and add no explicit animal sources.
Outlet 1 collects these sources. A delivered contribution unchanged within a pair
cancels from its absolute benefit. Whole-river loads and percentages still
require a complete baseline and a matching endpoint.
The [source balance](../delivery.md) shows why the transport assumption matters.

The [Fivemile decision studies](../science/readme.md) use the packaged
statistical annual model on 309 crop units. They ask how much mass
leaves that crop area under different management assumptions. Additional
studies isolate the effects of susceptible mass and hydraulic contact.
The [whole-host comparison](../science/transport/readme.md) evaluates
PLET/RUSLE on ten original hosts with their own input data.

For public data used in the sensitivity cases, see the
[empirical evidence register](../empirical/evidence.csv), the
[original sources](../empirical/sources.csv) and the
[monitoring boundaries](../empirical/boundaries/readme.md).

## Interpreting the decision register

The `topic` column groups decisions by scientific question. D29–D31
record study design choices made on 13 December 2026. The other 28
entries remain under review. All 31 reviewer and review-date fields are
blank. A design choice does not establish scientific approval or agency
endorsement. See the [parameter guide](#from-evidence-to-inputs) for
the assumptions used in the lead studies.

**D29 · Long-term average annual benefit.** Compare each intervention with
current management under the same documented reference climate. Use the
paired baseline minus treated mean annual export in kg/yr for total nitrogen
(TN), total phosphorus (TP) and total suspended solids (TSS). A positive
benefit means less export. An empty inventory in a shipped control omits new
placements. It cannot establish which practices farmers already use. Establish
the starting management and credit only additional treatment before making a
prospective estimate. The reference period remains open.

For a long-term target, first average over transient events at a fixed
plan, landscape and shared assumptions. The current reports count
individual evaluations. In the decision studies a replicate resamples
placement outcomes while preserving the field map, practice effects
and failure probability. Average these replicates within each cell to
estimate expected performance under those assumptions. The
[EF-10 design](../fivemile/attainment/readme.md) isolates each plan in a
block so its parameter-set means provide those averages. Reliability
across weather years is a separate question (E8).

**D30 · Separate incomplete knowledge from conditional variation.** Epistemic
uncertainty concerns what we do not know, such as a regional mean effect.
Aleatory variability describes differences that remain among comparable
fields or events under the same assumptions. Record what each draw represents,
where it applies, how long it persists and which other draws depend on it.
Drawing a new regional mean independently for each field would make this
uncertainty shrink artificially as more fields enter a plan.

| Quantity | Proposed treatment in the primary study | What to check |
|---|---|---|
| Geography, current management, reference climate and strategy constraints | Hold fixed within each comparison. Use named cases for disputed boundaries or time windows. | Verify actual inputs on both sides of every pair. |
| Implementation | Save each inventory with fields, ordered practices, treated areas and costs. Replay it across compatible parameter sets. | Compare physical records. A common seed can select different fields under different eligibility rules. |
| Epistemic uncertainty | Draw an uncertain class mean once per parameter set and share it across relevant fields, inventories and replicates. | Changing the replicate seed must preserve the shared values. Use scenarios when weights lack support. |
| Conditional variability | Draw differences among comparable installations at the relevant field or installation level. Keep persistent differences fixed over the installation lifetime. | Integrate transient establishment events separately. Check that effectiveness estimates do not already include failures. |
| Costs | Reprice the same placements before studying how a binding budget changes enrollment. | Separate regional price conditions from site costs. Keep booked prices fixed across scientific replays. |
| Model structure and mixed evidence | Evaluate each formulation separately. Retain a mixed label when available data combine unknown causes. | Identify unmatched pathways and compare native and harmonized cases. Pooling formulations requires justified weights. |

**D31 · Compare contributions and decisions.** Within each strategy, pollutant
and formulation, cross saved inventories with shared parameter sets. Repeat
conditional responses within cells. Report the inventory, shared parameter,
interaction and within-cell components of the [finite-grid variance](../../../docs/uncertainty_analysis.md#summaries-and-finite-grid-variance-partition).
Check that they sum to the observed variance. Leave shares undefined for a
constant response. With few replicates, cell means can still contain sampling
noise. Use matched experiments to isolate individual mechanisms.

Compare paired differences and ranking changes under explicit area or cost
constraints. Set a decision-relevant precision goal before the full run.
Preserve shared draws and complete replicate blocks when estimating
[Monte Carlo error](../research/monte_carlo.md). Increasing replicates alone cannot
resolve uncertainty in a mean sampled just a few times.

## From evidence to inputs

The table traces the [three lead comparisons](../studies.md) to their
inputs. Confidence describes what each source can establish. Alternative scientific assumptions
carry no probability weights across scenarios. See [the source guide](source_guide.csv) for
S codes and [the empirical manifest](../empirical/sources.csv) for file
versions. All modeled masses are annual. A source year does not set the
weather year of a simulation.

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

The [experiment matrix](experiment_matrix.csv) distinguishes the proposed
primary study (E1–E7) from the narrower demonstrations already run.
`study_scope` identifies the tested question. Open each
`run_guides` path relative to `examples/east_fork/` and look for the
listed `result_files` under the corresponding output directory. The
`interpretation_limit` column identifies remaining assumptions. Each
guide points to the actual inputs. E8 is future work.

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
(S01) targets about 1,363 acres (552 ha) near streams in upper Fivemile and
Pleasant Run. It emphasizes field edges over a five-year cycle. Keep unique
hectares separate from the annual sum of hectares treated. The load calculation
uses 1,400 acres (567 ha). Footnote a links the projected 4,293 lb TN/yr and
2,767 lb TP/yr to the 50th percentile of SWAT runs. Multiplying by 0.45359237
gives about 1,947 kg TN/yr and 1,255 kg TP/yr. Keep those totals with the
modeled acreage. They cannot establish field efficiencies or enrollment.
The pilot borrows the 1,400-acre scale. Check the original model accounting,
priority polygons and repeat contracts before reconstructing the project.

### D08 and D24 · What does a random placement represent?

The [cultivated watershed study](../watershed/study_cultivated.yaml)
intersects 2,435 crop-dominant hosts with Annual NLCD class 82. Seven
intersections fall below the 900 m² threshold. Their land remains in the
source budget. The [original controls](../eligibility.md) retain the historical
exclusions of parcels 1 and 3. The remaining 2,433 hosts cover 48,017.37 ha. A host can include
uncropped land. Its HUC overlap fraction measures drainage geography.
The [landscape check](../landscape/readme.md) measures the 2024 cultivated
fraction, tests two narrower crop histories and separates verified new area
from land with unknown management. Operational boundaries still need review.
Uniform host proposals give small and large sites the same initial chance while adding
different hectares. Compare area-weighted proposals and risk targeting under
a common constraint before interpreting placement as participation behavior.

The PLET `input_land_cover.notes` also identify two barren parcels mapped to
pastureland and two woody wetland parcels mapped to forest. These are modeling
assumptions about source loads. Review them separately from field eligibility.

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

The [source comparison](../sources/readme.md) follows the crop screen into
annual water and nutrient calculations. Compare the two background models
first. Test the management adjustment within the statistical model. The
[livestock studies](../livestock/readme.md) have a separate boundary. Before
combining budgets, verify how much manure-derived export is already included
in the background rates and reconcile the areas covered.
The [source inventory](../sources/source_scope.csv) identifies omissions that
limit interpretation at the river outlet.

## D11, D16 and D17 · Where does the reduction occur?

Use the [transport comparison](../transport/readme.md) to distinguish
gross erosion, field export, regional delivery and lake passage. It tests
how much of each load reaches a practice and how much of the resulting
change could reach another location. The [monitoring screen](../transport/monitoring.csv)
identifies station ambiguities and locations previously used for model tuning.

## D18–D23 · What changes when the practice or payer changes?

The [crop-only comparison](../practices/readme.md) uses the same land
and starting loads for three separate treatment assumptions. It checks
annual mass and cost per placement, including the effects of a public
budget on the affordable area. Use the [field contrasts](../practices/field_evidence.md)
to distinguish tile nitrate from total nitrogen and the
[performance cases](../practices/stacks.md) to check overlap and
establishment. The [Ohio payment comparison](../practices/costs.md)
sets an explicit year and payer for this experiment. The FY 2025 gross
benchmark is common to both scientific parameterizations.

## D24–D27 · How much can we learn from a paired pilot?

The [Fivemile pilot](../fivemile/pilot/readme.md) uses the framework's
`BMPStrategy` to generate new enrollment. It saves those inventories
for replay across its scientific cases. Replaying a plan preserves
the fields. Count the plan once when measuring enrollment variation.

The [paired decision studies](../science/readme.md) use the same crop footprint
under uniform, crop-area and drainage weighting. Mapped drainage changes
the selection weights. It does not establish an export rate. The
framework samples eligible fields without replacement.

| Program family | Alternatives | Comparison |
|---|---:|---|
| Equal budget | 9 | Each practice has $87,990. Enrollment stops at the first unaffordable field. |
| Matched land | 9 | Each rule and draw uses the same whole fields for all three practices, up to 1,400 acres. There is no dollar cap. |
| Prior use | 6 | No-till or cover crops on eligible fields under $87,990. The supplied masks vary by block and inventory ID. The baseline retains every field. |

The [crop controls](../science/controls/readme.md) separate changes in
load rates, pathway shares and spatial dependence. Read the
`background_pathways` diagnostics to track total field mass. The
[four decision cases](../science/readme.md#four-paired-decision-cases)
also vary response profiles and placement outcomes. Each response
profile shares effects and a failure probability across maps. The model
draws events by placement and retains 25% of the signed effect after
failure. A pathway change and an exposure change answer different
questions. In the partial-response case, shallow TP receives nutrient
management credit only on the susceptible mass. Sediment can bypass
a waterway entirely.

For each price, the expanded comparison represents 24 programs × four cases
× two independent blocks × two inventories × two maps × two response
profiles × two replicates. That gives 3,072 annual records per schedule.
The three-price workflow evaluates 3,840 cases and reuses responses
for 5,376 matching plans and scientific draws. Each annual record
contains TN, TP and TSS. Inspect `report/primary_tp.csv` in the
[three-price comparison](../science/economics.md). A positive difference
means nutrient management avoids more TP than no-till. Only the two
block differences determine the Monte Carlo standard error for each row.
These results provide an illustration of precision with one degree of
freedom. They cannot establish a robust policy ranking.

S54 motivates stability checks and S55 provides a precedent for
separating placement and adoption scenarios. Neither supplies
Fivemile participation probabilities or local effect sizes.

## Review and reproduce

Start in the register. Each ID identifies a decision, its current claim,
a repository-relative locator, candidate sources, missing evidence, an
alternative and a check. The [source guide](source_guide.csv) separates
possible uses from limits. [EPA model guidance, section 4.2.3.3](https://www.epa.gov/sites/default/files/2015-04/documents/cred_guidance_0309.pdf#page=39)
(S28) explains the role of sensitivity and uncertainty analysis. D29–D31
are study choices. All other entries remain under review.

Before adopting a value, record the exact source edition and table or row,
the comparator, units, transformation, applicability, remaining uncertainty
and review date. For a design assumption give the reason and competing case.
Retain blanks for pending decisions. Keep evaluation sites or periods apart
from fitting data. Use aggregated or authorized records for distribution.

After [installation](../../../readme.md#install), run from the repository root.

```bash
python -m pytest examples/east_fork/tests/test_controls.py examples/east_fork/tests/test_evidence.py
```

The offline checks cover record links, the four control designs, the worked
example and the [file inventory](baseline_files.csv). Paths in that inventory
start at `examples/east_fork`. SHA-256 covers the four distributed input
packages and their reference files. The [supplementary index](supplementary_inputs.csv)
covers the baseline inventory, evidence tables, land and transport inputs
and practice costs. For text inputs, the verifier normalizes CRLF to LF.
It hashes binary files as supplied. A difference calls for comparing
the affected inputs with their decisions. Even an equivalent GeoPackage
rebuild can change file bytes. Keep experimental alternatives outside these
control directories. The check runs offline and cannot establish the quality
of an external source. For model reruns use the [verification commands](../research/verification.md).
