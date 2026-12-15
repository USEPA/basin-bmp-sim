# How much does the choice of fields change the result?

On the **same cropped land**, the reference calculation gives cover
crops a small advantage over nutrient management for total nitrogen
(TN). Cover crops come out ahead in **50.7%** of paired simulations.
Let the two practices respond favorably or unfavorably together on
each pathway and that share becomes **63.6%**, even though both
expected benefits stay the same. The evidence for how the two
responses vary together matters to the decision.

With **the same public spending limit**, nutrient management reaches
about 2.64 times as many hectares. The following results average 576
uniformly ordered plans. For each plan we integrated the assumed source
and treatment distributions analytically. These are changes at the crop
source in Fivemile Creek, Ohio. They describe the assumptions of an
exploratory experiment. Local additional adoption, starting loads,
treatment effects and downstream delivery still need verification.

| Practice | Same land, ha | TN avoided, kg/yr | Public cap, ha | TN avoided, kg/yr | TP avoided, kg/yr | TSS avoided, kg/yr |
|---|---:|---:|---:|---:|---:|---:|
| No-till, 329 | 556.6 | 988 | 2,046.5 | 3,632 | 321 | 317,841 |
| Cover crops, 340 | 556.6 | 4,446 | 556.6 | 4,446 | 112 | 74,095 |
| Nutrient management, 590 | 556.6 | 4,384 | 1,471.3 | 11,589 | 450 | 16,322 |

The last four columns use an $87,990 public cap and the statistical
response case. TP means total phosphorus and TSS means total suspended
solids. The pilot considers three mutually exclusive program designs.
Adding their benefits would count the same land and loads repeatedly.

## What changes the answer?

**Which water reaches the practice?** On identical land, cover crops
avoid an expected 62 kg TN/yr more than nutrient management with the
statistical pathway assumptions. The difference is +212 kg/yr if shallow
benefits apply only to mapped tile area and deep effects are zero. With
only the PLET surface coefficients it is −74 kg/yr. Removing subsurface credit alone still favors cover crops. The
[controlled comparison](../demonstration/readme.md) isolates the sign
change when the surface coefficients change. Inspect the [field comparisons](../practices/field_evidence.md)
and [pathway evidence](../transport/readme.md) before preferring a case.

**Does targeting drainage work?** Under the cap, weighting offers toward
drainage instead of crop area alone changes cover crop enrollment from
552.7 to 552.4 ha. Mapped drainage within those areas rises from 66.5
to 88.3 ha. With shallow credit limited to that overlap, the expected
gain from targeting is 87 kg TN/yr. With uniform per-hectare responses
the difference is −2 kg/yr. The first calculation assigns value to the
same map used for targeting. Independent field or tile measurements are
needed to test that targeting hypothesis.

**What if the starting loads are wrong together?** Giving each unit its
own persistent load draw produces a 5th–95th percentile range of
2,713–6,586 kg TN/yr for cover crops on matching uniformly selected land.
With one common draw it becomes 502–12,516 kg/yr at the same expected
benefit. The fraction above the illustrative 2,000 kg/yr reference falls
from 99.6% to 72.6%. Shared error persists as the program expands. An
outside contribution delivered unchanged in each additive pair cancels
from the mass difference. Starting loads on the treated land multiply the
response directly. Whole-watershed percentages, outlet compliance and
interception of outside loads need separate accounting.

**Who already uses the practice?** Excluding hypothetical existing no-till
reduces average eligible enrollment under the cap from 2,046 to 1,453 ha
in the uniform case. Spending falls to about $62,142. Additionality can
matter more than the order of offers. These proxy exclusions cannot
identify which fields would actually change.

## Run the comparison

From the installed repository root, use fresh destinations. All inputs
are local. The second command reproduces the smaller precision trial.

```bash
python -m scripts.east_fork_pilot outputs/east_fork_pilot
python -m scripts.east_fork_pilot outputs/east_fork_pilot_24 --parameters 24
```

The [runner](../../../scripts/east_fork_pilot.py) leaves the distributed
studies intact. It needs about 625 MiB of temporary grid storage at
the default size. Use `--keep-grids` to retain those arrays. A fast
plumbing check can use `--blocks 2 --inventories 3 --parameters 3 --replicates 2`.
Use `--seed` to repeat with a different root seed.

## D24 and D26 · How a plan is built

The [land screen](land.md) supplies 309 candidate units covering
3,635.75 ha, including 399.44 ha of mapped drainage overlap. A unit is
the retained portion of a parent parcel in this HUC. It receives a
single practice on its full retained area. Assuming all three practices
are possible everywhere keeps a common comparison pool. Verify previous
management and agronomic suitability before applying the results.

The [Fivemile plan](../evidence/readme.md#d03--which-acreage-belongs-in-the-comparison)
(S01, Project 1a) models 1,400 acres and describes a different priority
area of about 1,363 acres. We borrow the modeled area as a scale. This
experiment neither identifies its priority polygons nor reproduces SWAT.

- **Matched** uses the longest ordered prefix within 1,400 acres
  (566.56 ha). Each practice gets identical land within a draw and rule.
  Different rules can stop at slightly different areas.
- **Budget** uses 1,400 acres times $62.85 per acre for the FY 2025 Ohio
  basic cover crop payment. This gives a transparent hypothetical public
  limit of $87,990. The other practices draw from the same limit at their
  own rates. Stop before the first unaffordable unit. Smaller units later
  in the order cannot jump the queue. The resulting unspent balance
  explains why actual spending varies.
- **Prior** first excludes units with simulated prior use. Apply the
  budget rule to the remaining order. Divide cover crop or no-till acres
  by the sum of reported tillage acres across six counties (S15, 2022
  Census, [county inputs](../landscape/county_practices.csv)). Give
  each unit an independent exclusion probability of 7.00% or 59.81%,
  respectively. This recovers the proxy area fraction in expectation
  under independence from size. The controls do not establish local
  practice prevalence or spatial clustering. Keep the two masks separate.
  There is no comparable nutrient management proxy here.

Use [Ohio payment and resource costs](../practices/costs.md) (S45–S46).
Each placement is priced once to the cent. The producer residual equals
gross resource cost less public payment. A second residual raises gross
costs 10% with payments and enrollment unchanged. These are one
implementation's dollars. Neither lifetime savings nor contract renewal
is included. `public_per_kg` divides mean booked payment by integrated
annual avoided mass, with nonpositive denominators left blank.

### Why three offer rules?

[Martin et al. (2021), Table 1, scenarios 14–16](https://scavia.seas.umich.edu/wp-content/uploads/2020/12/Martin-et-al-2020.pdf#page=4)
(S55) illustrate separate questions about placement and likely adoption
in the Maumee. The Fivemile rules are design choices. Uniform offers give
each parent the same initial chance. Area weights give each crop hectare
equal influence on the first offer. Drainage weights average the unit's
share of total crop area and its share of total mapped tile overlap.
An equal blend provides a midpoint between two screens while keeping
units with no mapped tile eligible. It has no fitted participation meaning.

For each unit draw an independent exponential time with mean one, divide
by its weight and sort smallest first. The probability a unit comes
first equals its weight divided by the total weight. The memoryless
property gives the same rule among units still in the queue. Reuse the
underlying times across rules and costs. The [plan generator](../../../scripts/east_fork_pilot_plans.py)
keeps the orders and actual inclusion frequencies. A proposal weight
alone cannot predict final enrollment under a cap.

## D25 and D30 · Which quantities vary together?

Use the [statistical reference](../statistical/deterministic/formulation.yaml)
with fixed pathway shares and unit delivery. The long-term response
represents an average year with no explicit weather sequence. Hold
geography, crops, prices, methods and reporting point fixed within each
comparison. Keep uncertainties with poorly known probabilities in separate
cases. The [source guide](../evidence/source_guide.csv) identifies what
each citation supports.

| Quantity | How it enters | Reason and limitation |
|---|---|---|
| Implementation | Draw one order and prior-use masks per inventory. Save each plan before varying the science. | A change of scientific assumptions cannot move fields or alter booked cost. |
| Shared effectiveness | Draw each practice × pollutant × pathway coefficient once per parameter set, shared over every unit, inventory and replicate. | This represents uncertainty about a common mean. Compare independent ranks with perfectly aligned ranks across practices. Neither dependence structure has local calibration. |
| Persistent loading | In the reference case a field gets a multiplier per pollutant within each inventory, parameter and replicate. All competing plans use that same field value in the pair. All pathways of that pollutant scale together. | The spatial pattern persists within the long-term paired realization. The next inventory, parameter set or replicate gets a fresh pattern. Independent field draws can average away uncertainty. The shared alternative tests the opposite limit. Historical source variability may combine multiple causes. |
| Establishment | One shared probability per parameter set, common to every practice. Integrate temporary failures before checking a threshold. | Reuse the stochastic control as a sensitivity. Practice-specific success data could change the ranking. |
| Case choice | Keep each case separate. | No probability weights for models, drainage scenarios or management histories are available. |

**Starting loads.** The control uses 25 kg TN, 1.3 kg TP and 250 kg
TSS per hectare per year. For each [stochastic input curve](../statistical/stochastic/parcels.gpkg),
connect the quantiles linearly including the endpoints and integrate
by trapezoids. Its mean is 34.5, 2.8325 or 508.75 kg/ha/yr, respectively.
Divide every knot by its corresponding mean before drawing a multiplier
by inverse interpolation. This preserves the curve's relative spread
while holding expected loads at the fixed control values. These are
illustrative load shapes. The [source assessment](../sources/readme.md)
describes the limits of transferring measured rates.

**Treatment.** Use the [efficiency ranges](../statistical/stochastic/bmp_efficiency.csv)
as bounds. Around each nominal value take the largest symmetric interval
inside its bounds. A uniform draw is an explicit simple sensitivity
with the same mean, even for a signed response. It can omit a long
one-sided tail. For each parameter set draw failure probability p uniformly
from 0.05 to 0.25, following the [control experiment](../statistical/stochastic/evaluation.yaml).
At failure retain 25% of the signed effect. Expected performance is
(1 − p) + 0.25p, or 0.8875 on average. This assumes coefficients conditional
on successful operation. Applying a second failure penalty to an observed
average already including failed installations would double count it.
See the [performance review](../practices/stacks.md). This pilot does
not estimate separate between-installation variation in effectiveness.

### Calculate avoided mass

For each selected field and pathway, multiply exposed hectares by the
baseline rate, load multiplier, signed treatment effect and expected
performance. Sum across pathways and units. Baseline minus scenario is
positive for a reduction. No stacked treatment, animal operations, channel
processes or lake retention enter this source calculation.

| Case | Change from the statistical reference |
|---|---|
| `statistical` | Surface, shallow and deep responses on the full cropped area. Nitrogen and phosphorus use 30%, 40% and 30% of loading. Sediment is all surface. |
| `mapped` | Surface on all selected crop hectares, shallow on mapped tile hectares alone and zero deep credit. Uncredited mass remains in the baseline. The map (S42–S43) cannot identify every subsurface pathway. |
| `adverse` | Cover crop TP only. In the mapped case replace shallow response by −0.20, the control's lower limit. S19 and S21 motivate testing the sign. The value is a stress test. Even the weakest surface benefit exceeds the adverse component at the largest mapped fraction here. A zero simulated frequency of net increases follows from these assumptions. |
| `plet_surface` | Use only the PLET surface fractions with statistical source rates and the same performance factor. This isolates coefficient transfer. A [full formulation comparison](../transport/readme.md) requires different inputs. |
| `shared_load` | Give all units a common multiplier for each pollutant and parameter set. Keep its marginal distribution unchanged. Conditional replicates are identical here. |
| `linked_response` | Give practices the same percentile within each pollutant and pathway. Hold the cover crop draw fixed and keep different pathways independent. |

For example, cover crop TN in the statistical case gives
7.5 × 0.35 + 10 × 0.45 + 7.5 × 0.25 = 9 kg/ha/yr before failure.
At 556.579 ha and an expected performance of 0.8875 this gives
4,446 kg/yr. The [calculation](../../../scripts/east_fork_pilot_science.py)
can integrate the mean exactly given the sampled plans because load,
response and transient performance are independent factors in each
product. Dependence between alternatives still changes the spread of
their difference. Pollutants have separate load and response draws.
The experiment supplies no calibrated joint probability of meeting
multiple targets.

## D27 and D31 · Can we resolve the comparison?

Following [EPA's Monte Carlo principles 7–9](https://www.epa.gov/sites/default/files/2014-11/documents/montecar.pdf)
(S54), assess simulation stability separately from the uncertainty in
the outcomes. Twelve independent blocks each cross 48 inventories with
96 shared parameter sets and four conditional replicates. Each option
has 221,184 outcomes but only 576 inventory draws and 1,152 parameter
sets. The [precision notes](precision.md) explain which observations are
independent and why a variance share cannot establish causality.

- The simulated mean difference for matched cover crops minus nutrient
  management in TN has a Monte Carlo standard error of 35.9 kg/yr, down
  from 63.1 with 24 parameter sets per block. The paired win fraction's
  error falls from 2.82 to 1.51 percentage points. Shared settings account
  for 97.2% of observed within-grid variance in that difference. Holding
  land identical by design removes much of the placement effect.
- The reference levels of 2,000 kg TN, 100 kg TP and 40,000 kg TSS per
  year are scale checks. TN is near the rounded S01 modeled example.
  For TP and TSS the round numbers help distinguish outcomes within the
  range of the demonstration. None establishes a regulatory objective
  or an annual success probability.
- Pilot tolerances are 2.5% of the respective reference masses (50,
  2.5 and 1,000 kg/yr) and two percentage points for fractions. They are
  numerical diagnostics. Management significance needs its own criterion.
  Of 369 outcome means, 108 simulated and three analytically integrated
  means exceed their respective tolerances. Six are constant. Retain
  unresolved rows. Increase the number of full blocks or the limiting
  axis before using a close ranking.

## Read the outputs

| File | Interpretation |
|---|---|
| `summary.csv` | One row per pollutant, case, rule, constraint and CPS. Use `integrated` for the expected reduction over sampled plans, `mean` for the simulation check and p05, p50 and p95 for descriptive simulated percentiles in kg/yr. Attainment counts outcomes at or above the stated mass. Increase counts negative reductions. |
| `paired.csv` | Left minus right within aligned draws. Keys are rule/constraint/CPS. Win requires a positive difference above 10⁻⁹ kg/yr. Ties allow that numerical tolerance. The attainment gap is left minus right in fractions. Each variance partition applies to the difference itself. |
| `blocks.csv`, `paired_blocks.csv` | Independent repeats for precision. Variance shares in both summaries weight each block by within-grid variance. A half-axis shift compares the first half on one axis with the full grid, averaged across blocks. |
| `costs.csv`, `plans.csv.gz`, `orders.csv.gz` | Means over actual plans, individual enrolled IDs in order, and full candidate permutations. Read compressed files directly with pandas. |
| `fields.gpkg`, `fields.csv`, `inclusion.csv`, `prior_use.csv` | Projected units, areas and price components in cents, observed inclusion by unit, and county proxy arithmetic. |
| `design.json`, `parameters.csv`, `rates.csv`, `responses.csv`, `source_curves.csv` | Seed and dimensions, shared inputs, pathway rates, coefficients and normalized curves. The pathway suffixes 0, 1 and 2 mean surface, shallow and deep. |
| `replay.csv`, `replay_multipliers.csv`, `replay_inventories.json` | [Annual evaluator checks](../../../scripts/east_fork_pilot_replay.py) of six actual plans for the first draw. All 92 checks reconcile the annual mass difference and the sum of placement impacts. Reassigning unexposed shallow mass to the nonresponsive column in this check preserves the baseline. It implies no physical change in deep flow. |

The optional `grids` directory contains one CSV of ordered option keys per
pollutant and a corresponding `.bin` of little-endian doubles. Read with
`numpy.fromfile(path, dtype="<f8")` and reshape in C order to blocks ×
keys × inventories × parameter sets × replicates. Each block uses PCG64
streams keyed by the root seed, block, random axis and relevant identifiers.
Increasing one axis preserves the earlier draws. Keep the ordered candidate
pool fixed for a direct replay.
