# What can East Fork tell us about BMP benefits?

[Run the four controls](../readme.md) · [Decision register](decision_register.csv) · [Source guide](source_guide.csv) · [Proposed experiments](experiment_matrix.csv) · [Baseline files](baseline_files.csv)

How much does the choice of fields and practices change predicted long-term
benefits? How much depends on what we know about pollutant loads and treatment
effects? A useful comparison also asks whether better information could change
which plan we would choose.

The four existing studies are **computational controls**. They represent 2,563
parcels covering 38.03% of the domain plus two illustrative animal operations.
Outlet 1 collects these sources. A delivered contribution unchanged within a pair
cancels from its absolute benefit. Whole-river loads and percentages still
require a complete baseline and a matching endpoint.
The [source balance](../delivery.md) shows why the transport assumption matters.

The [Fivemile pilot](../pilot/readme.md) is a separate crop-source
comparison. Its eight program studies use the packaged statistical annual
model on 309 agricultural units. Additional tests isolate the effects of
susceptible mass and hydraulic contact.
The [whole-host comparison](../demonstration/readme.md) also evaluates
PLET/RUSLE on ten original hosts with their own input data.

## Three confirmed decisions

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
individual evaluations. In the stochastic pilot a replicate resamples
placement outcomes while preserving the field map, practice effects
and failure probability. Average these replicates within each cell to
estimate expected performance under those assumptions. Reliability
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
[Monte Carlo error](../monte_carlo.md). Increasing replicates alone cannot
resolve uncertainty in a mean sampled just a few times. The [experiment
matrix](experiment_matrix.csv) proposes E1–E7 for this comparison. It is a
design record. It does not configure the runner.

## What the controls actually vary

The [four study designs](../verification.md#published-designs) have seven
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
  Fivemile stochastic study shares practice effects through a
  response seed and field rates through a landscape seed.
- The [matched field experiment](../verification.md#matched-field-experiment)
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

Reproduce these counts with the [study runner](../../../scripts/east_fork_studies.py)
from the repository root after installation. Choose a fresh output directory.
It stages copies with detailed retention and checks reconstructed decisions
against the reports. This command omits the large study with different targets.

```bash
python -m scripts.east_fork_studies ../east_fork_controls --study statistical_deterministic --study plet_rusle_deterministic --study plet_rusle_stochastic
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

Of 2,435 parcels classified as predominantly cropland in the 2024 Annual NLCD
records (S29), the [eligibility rule](../eligibility.md) excludes both simulated
feedlot hosts. The remaining 2,433 hosts cover 48,017.37 ha. A host can include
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
$83.80/ac divided by 0.40468564224 ha/ac, or about $207.07/ha. The
[archived components](../verification.md#reproduce-the-earlier-cost-tables)
gave $95/ha in the fixed case and $163.30/ha in expectation. That comparison
changed the center of the cost distribution as well as its spread.

## D10–D15 · Annual source accounting

The [source comparison](../sources/readme.md) follows the crop screen into
annual water and nutrient calculations. Compare the two animal-free backgrounds
first. Use the separate management and animal cases to see what changes.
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

The [Fivemile pilot](../pilot/readme.md) uses the
[three-year crop footprint](../pilot/land.md). It compares random offers,
area weighting and additional weight on mapped drainage. The matched-land
comparison uses the same units across practices within each offer rule.
The $87,990 cap allows affordable acreage to vary by practice. Prior-use
exclusions apply only to no-till and cover crops under the cap. These
choices give 24 strategies with eight saved inventories each by default.

| Pilot study | Inputs and sampling | Default evaluations |
|---|---|---:|
| Fixed | Nominal source rates and practice effects with no failures. Only the selected fields vary within a strategy. | 24 × 8 = 192 |
| Persistent loads | Independent field rates on four maps. Each plan sees all four with nominal practice effects and no failures. | 24 × 8 × 4 = 768 |
| Stochastic | The same four maps crossed with two shared response settings and two conditional replicates. | 24 × 8 × 4 × 2 × 2 = 3,072 |
| Pathways | One wide case on uniform loads and two spreads on independent field loads. | 3 × 24 × 8 × 4 = 2,304 |
| Spatial sharing | Shared cell draws with probability 0.7 or a single regional draw per pollutant. | 2 × 24 × 8 × 4 = 1,536 |

The [input builder](../../../scripts/east_fork_framework_inputs.py) scales
each source quantile curve to the fixed rate using its integrated mean.
This preserves expectations while allowing the modeled total to vary
across maps. The annual evaluator retains the same rates for each field
and pollutant on each map. Inspect `background_pathways.csv.gz` for the
simulated mass distribution before treatment in the independent-rate control.
The [sensitivity studies](../pilot/readme.md#can-pathway-shares-reverse-a-ranking)
vary pathway shares separately from spatial sharing. The drainage screen changes enrollment weights only.

For the stochastic study, the widest symmetric uniform interval inside
each practice's effect bounds centers on the nominal fraction. A zero-width
interval stays constant. Each response setting supplies one profile per
practice and pollutant and one failure probability across all maps.
The model draws events by placement. Failed placements retain 25% of the
signed effect. Differences from the persistent-load study combine these
changes, including reduced expected performance from failures.

Within each main case, compare strategies at matching inventory, parameter
and replicate IDs. For [exposure tests](../pilot/readme.md#how-much-mass-can-a-practice-affect),
distinguish phosphorus outside the scope of a timing change from sediment
physically bypassing treatment. These experiments have separate assumptions
and receive no probability weights. See the [precision notes](../pilot/precision.md) before
interpreting ranks or target frequencies. S54 motivates stability checks
and S55 provides a precedent for separating placement and adoption scenarios.
Neither supplies Fivemile participation probabilities or local effect sizes.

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
python -m pytest scripts/test_east_fork_evidence.py
```

The offline checks cover record links, the four control designs, the worked
example and the [file inventory](baseline_files.csv). Paths in that inventory
start at `examples/east_fork`. SHA-256 covers the four distributed input
packages and their reference files. The [supplementary index](../demonstration/inputs.csv)
also records the archived price tables. Convert CRLF to LF for CSV and
YAML in the baseline inventory. Hash all other bytes as supplied. A difference calls for comparing
the affected inputs with their decisions. Even an equivalent GeoPackage
rebuild can change file bytes. Keep experimental alternatives outside these
control directories. The check runs offline and cannot establish the quality
of an external source. For model reruns use the [verification commands](../verification.md).
