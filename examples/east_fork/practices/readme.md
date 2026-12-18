# Which practice works best on the same cropped land?

In the ten-unit comparison, cover crops avoid **20 kg more nitrogen per
year** than nutrient management under the original statistical response.
With the same starting loads and PLET surface coefficients, nutrient
management avoids **24 kg more**. On a fixed public budget, the amount
of land we can treat can change the answer again.

This exercise compares **additional** treatment. It asks what follows if
the selected crop areas can make the specified change. It cannot establish
their current management or predict an observed river response.

[Field evidence](field_evidence.md) · [Costs and payments](costs.md) ·
[Combined practices and performance](stacks.md) · [Sources](../evidence/source_guide.csv)

## Run or reuse the comparison

After [installation](../../../readme.md#install), choose a fresh directory
and run from the repository root. All inputs are local. The following
PowerShell commands prepare 21 ordinary studies, run them through the
framework and check the retained records before calculating contrasts.
See [workflows](../research/workflows.md) for the other study groups.

```powershell
$root = "outputs/east_fork_practices"
python -m examples.east_fork.tools.cases practices $root
if ($LASTEXITCODE) { throw "Preparation failed" }
Import-Csv "$root/studies.csv" | ForEach-Object {
    basin-bmp-run "$root/$($_.study)" "$root/$($_.output)"
    if ($LASTEXITCODE) { throw "Study failed $($_.study)" }
}
python -m examples.east_fork.tools.cases practices $root --collect
```

Check the accounting and practice responses separately with
`python -m pytest examples/east_fork/tests/test_practices.py examples/east_fork/tests/test_prices.py`.

This standalone ten-host study defaults to `statewide_standard` to preserve
the historical comparison below. For a separate comparison, choose
`county_standard` or `county_hu` with `--payment-schedule` during preparation. Check
`inputs/pricing.json` for the [rates](costs.md) used in each run. The
[Fivemile pilot](../research/pilot/readme.md#choose-prices-and-limits) defaults
to `county_standard`.

Start with `benefits.csv` for the three ten-unit studies. The
[preparation and analysis code](../tools/responses.py) writes a
portable `inputs/` folder and checks all nine evaluations after the
framework evaluates three plans under each response assumption.
Eight additional studies isolate the phosphorus mechanisms.
Ten first-host studies cover full and reduced performance, including
both practice orders. The `studies` folder keeps all 21 studies and their
49 annual evaluations. Generate standard reports and diagnostic tables
directly from the saved runs.

```bash
basin-bmp-report outputs/east_fork_practices/studies/control --diagnostics
basin-bmp-report outputs/east_fork_practices/studies/stacks --diagnostics
basin-bmp-report outputs/east_fork_practices/studies/tp_all_recent_tile_p_avoided --diagnostics
basin-bmp-report outputs/east_fork_practices/studies/stacks_r25_340 --diagnostics
```

For the other two ten-unit response reports, replace `control` with `surface_only` or `plet_surface`.
The three ten-unit studies use the statistical source formulation. Only the treatment
coefficients change. In a copy of the inputs, change `cost_table` in the
chosen study to `price_resource.csv` for gross costs. The budget then
applies to implementation costs. Keep `price_public.csv` for the default
public spending comparison. The two tables describe the same operations.
Run a modified study in a fresh directory with `basin-bmp-run`.

## Match the land, then the annual mass

Start with the [first matched draw](../tools/enrollment.py)
used in the [transport comparison](../transport/readme.md). The original ten
hosts cover 200.92 ha. Intersect them with the 2024 Annual NLCD cultivated
class (S29–S30). Reunite the pieces of each parent across subwatershed
boundaries. This gives ten new units totaling **162.00 ha**, of which
**25.42 ha** overlap the AgTile-US drainage screen (S42–S43). The model
now treats and prices the entire cropped unit. The old host area is kept
only for the comparison. A unit can contain disconnected pixels. Check
actual boundaries, crop, operations and participation before enrollment.

This is a comparison of the same land under alternative practices. It assumes
all ten units can make the corresponding change in each alternative.
Equal proposal weights determine a common ordering. A full plan uses all
units. The order of the new inventories determines the budget steps and
can differ from the original host selection order.

The background is 25 kg TN, 1.30 kg TP and 250 kg TSS per hectare per year
with the [control split](../statistical/pathways.md). Point 1 sums the ten
independent units at unit delivery. There is no simulated livestock, routing
between units, additional weather sampling or failure. These choices isolate
the effect of a treatment assumption. The statistical numbers are assumed
annual rates. A repeated annual benefit requires the same operation and
reference conditions to continue. Other contributions cancel from avoided
kg/yr only when they reach the endpoint unchanged and additively. Never
scale these ten units to the watershed or use their total as its denominator.

## D18–D20 · Isolate the practice response

Multiply the starting mass in each pathway by its signed treatment fraction
and sum within a pollutant. The following are **kg TN/yr avoided** on all
162.00 ha. A positive value means less export. The standard report's
`change` is the negative of this quantity.

| Response experiment | No-till 329 | Cover crop 340 | Nutrient management 590 |
|---|---:|---:|---:|
| Original statistical fractions | 324.01 | 1,458.03 | 1,437.78 |
| Original surface fractions alone | 182.25 | 425.26 | 364.51 |
| PLET surface fractions alone | 157.95 | 243.00 | 267.31 |

- `control` uses [the fixed statistical fractions](../statistical/deterministic/bmp_efficiency.csv).
  For example, the cover crop avoids 7.5 × 0.35 + 10 × 0.45 + 7.5 × 0.25
  = 9 kg TN/ha/yr. Nutrient management avoids 8.875.
- `surface_only` holds those surface fractions constant. Setting both
  subsurface effects to zero removes 1,033 kg/yr of cover crop credit.
  The original surface coefficients still favor cover crops (35% vs 30%).
- `plet_surface` keeps both subsurface effects at zero and substitutes
  [the PLET surface table](../plet_rusle/deterministic/bmp_efficiency.csv)
  (S18). The surface fractions now favor nutrient management (22% vs 20%).
  This second change reverses their nitrogen ranking. Hydrology, erosion,
  delivery and baselines remain fixed. See the [full formulation comparison](../transport/readme.md)
  for separate transport effects.

Conditions differ by practice. The PLET transfer requires at least 60%
residue for 329, Group A cover at normal planting for 340, high tillage
for its TP and sediment credit, and a determined rate plus additional
considerations for 590. The run assumes these conditions only to test the
coefficients. Field-level verification is pending. Do not credit a practice
already in the baseline or count a rate cut twice. Eligibility under a cost
schedule cannot demonstrate a matching pollutant effect.

### When could phosphorus increase?

The [component tests](../tools/responses.py)
give no credit to pathways outside the stated mechanism. Each row of
`phosphorus.csv` links to a separate conditional study in its `run`
column. The verified control plan must be identical for the practice
under each substitution. A `source_pid` rule sets the exposed fraction
of shallow TP on each unit to its mapped crop overlap fraction, with
a further 5% multiplier in the recent-application case. That case
assigns 100% removal only to the exposed fraction. Surface exposure
is complete and its efficiency varies by scenario. The annual model
records the signed removal in `bmp_exposure`. The negative TP export
change at outlet 1 gives the reported total. Do not add these
values to the full-plan totals. They use 63.18 kg TP/yr in surface runoff
on the ten units. For the tile comparison only, treat shallow TP on the
25.42 flagged hectares as a drainage proxy, 25.42 × 1.30 × 0.40 ≈ 13.22 kg/yr.
The map predicts exposure. No drain or connectivity is verified.

- **329 and P form.** Transferring the two Ohio surface ratios (S34) at
  the study's initial 25% dissolved share avoids 3.76 kg TP/yr. Setting
  dissolved and other P equal as a sensitivity instead increases export
  by 8.52 kg/yr. The [form calculation](field_evidence.md) explains the
  crossover at 32.65%. Avoid using this ratio on tile or deep losses.
- **340 and tillage.** PLET's high-till surface credit alone gives 4.42
  kg TP/yr. Where high tillage is unverified, the no-credit case gives zero.
  The Ohio study (S19) supports testing an adverse tile response. The
  magnitude comes from the [illustrative statistical minimum](../statistical/stochastic/bmp_efficiency.csv)
  of −20% for shallow TP. Applying it only on flagged crops adds 2.64
  kg/yr to export. Combining it with the high-till case leaves 1.78 kg/yr
  avoided. Without surface credit the same case gives −2.64 kg/yr avoided.
- **590 and legacy P.** [Osterholz et al. (2024)](https://doi.org/10.1002/jeq2.20549)
  (S21) inferred that recent applications supplied an average 5% of annual
  tile TP in their Ohio and Indiana data. Their 14% figure refers to
  dissolved reactive P. Assuming the 5% share and eliminating **all** of
  that recent component while leaving legacy P unchanged gives only 0.66
  kg TP/yr here. The control's 25% shallow credit on the same mass gives
  3.30 kg/yr. A change in placement acting solely on those new losses
  cannot justify the larger credit under this split. The study pooled
  several fertilizer sources, including manure. This is a mechanism check,
  separate from the synthetic-only cost scenario. Fields with different
  soil tests, application histories or legacy responses need a new split.

### What does a change in fertilizer rate establish?

For 590, first document fertilizer source, amount, date, placement and
existing soil test recommendations. Hold everything else fixed when asking
about a rate change alone. In [S50 Table 1](tile_nitrate.csv), the
spring rate cut from 100% to 75% changes equal-phase tile nitrate-N
from 21.35 to 18.30 kg N/ha/yr. The cumulative reduction was statistically
inconclusive and corn yield fell. The comparison supplies neither a
25% TN removal rate nor a guaranteed savings. Use `nitrate.csv` to compare
that operation with a fall-to-split program and the **additional** cover
effect on the same split program. The [field guide](field_evidence.md)
explains crop phase, failure history and why the results stay in nitrate-N.

## D21–D22 · Combining effects and uncertainty

The [stack and performance experiment](stacks.md) uses the annual model
to test the three practices individually and 340 and 590 in both
orders on one unit. The `stack_states.csv` file links each fixed
performance outcome to its retained run. Probability weights on
those states in `stacks.csv` contrast independent and shared stress
while holding the failure probability fixed. No probabilities are assigned to
the three response tables or the published field contrasts. They address
different evidence and mechanisms. A mean measured across poor and good
years may already include establishment risk. Avoid an extra failure draw
on top of that mean. Treat unsupported increments as separate decisions
including a zero additional effect. Do not convert a literature range into
a probability distribution without evidence for its population and shape.

## D23 · Compare public spending on the same plan

The historical figures below use FY 2025 statewide standard payments
and nutrient scenario 370. Round the resource benchmark and payment to
cents separately on each placement, then subtract the payment to obtain
the benchmark residual. Compare one implementation with one year's
avoided mass.

| All ten units | Gross USD | Public USD | Benchmark residual USD | Public USD/kg TN, control |
|---|---:|---:|---:|---:|
| No-till | 9,235.34 | 6,929.53 | 2,305.81 | 21.39 |
| Cover crops | 33,546.71 | 25,160.01 | 8,386.70 | 17.26 |
| Nutrient management | 12,838.23 | 9,627.65 | 3,210.58 | 6.70 |

The small teaching studies supply the illustrative $20,000 budget and
100 kg TN/yr target. Neither threshold is a policy commitment. The entire
cover crop plan exceeds this budget. In the saved order, the first seven
units cost $17,149.18 and treat 110.42 ha, avoiding 993.80 kg TN/yr in
the control. The eighth would raise spending to $22,901.78. Both other
plans fit in full. A different order could use the remaining funds
differently. This rule stops before the first unaffordable placement.

## Reading the files

| Output | Interpretation |
|---|---|
| `inputs/`, `inventories.json`, `fields.csv` | Portable study definitions, booked plans in treatment order and crosswalk to original hosts by pid. |
| `studies/<response>/runs/cps_<code>/` | Detailed framework records for one plan, including outlet loads after each placement. |
| `studies/stacks/runs/`, `studies/stacks_r*/runs/` | First-unit records under full and reduced performance, including both orders and all three stand-alone practices. |
| `rates.csv`, `plan_costs.csv` | Unit rates and plan totals by practice and case. Where payments are known, `benchmark_residual_usd` equals `resource_usd` less `public_usd`. Actual `net_farm_usd` stays blank. |
| `components.csv`, `benefits.csv` | Retained pathway diagnostics and annual outlet results. Each pollutant repeats the same plan cost. Charge it once. A nonpositive benefit has no USD/kg entry. |
| `prefixes.csv` | All ordered steps including zero. TN, TP and TSS are baseline minus the saved outlet load after each step, in kg/yr. Within each response and CPS take the largest count affordable. Reordering or skipping units requires a new evaluation. |
| `phosphorus.csv`, `stack_states.csv` | Signed annual model results and paths to the retained runs, relative to the output directory. |
| `nitrate.csv`, `stacks.csv` | External summaries of published nitrate-N measurements and probability-weighted model states, respectively. |
