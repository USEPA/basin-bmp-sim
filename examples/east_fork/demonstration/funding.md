# What changes when the payment per acre changes?

The Fivemile example separates the price of keeping an existing treatment
from the amount of land a program can enroll. The two questions have
different answers even when the program has the same $87,990 to spend.

Start with the [framework funding comparison](../science/economics.md)
with no experiment flag. It uses county fields as the fixed reference.
For nutrient management alone, use the [590 price experiment](nutrient_prices.md).
For three targeting rules and prior-use exclusions, use the
[24-program comparison](programs.md).

## Check a one-draw statewide reference

From the repository root, choose a new output directory.

```bash
python -m scripts.east_fork_cost_comparison outputs/funding --study-workers 2
python -m scripts.east_fork_cost_comparison outputs/funding --verify
```

This creates a statewide reference under `source/` with seed 12701, one
block, one inventory, one landscape, one response profile and one
implementation draw. It runs the six uniform-offer programs and all four
[scientific cases](decisions.md#what-changes-across-the-four-cases).
Use this small run to check the mechanics. A single draw cannot establish
a ranking or quantify Monte Carlo precision.

## Use a complete decision review

Use a full [decision review](decisions.md) generated with `BMPStrategy`,
including its manifest, block folders, saved inventories and annual records.
For the integrated demonstration use its `decisions/` directory. A compact
summary lacks the physical inventory files. Keep the source intact and
write outside it. Create the source first if needed.

```bash
python -m scripts.east_fork_decisions outputs/fivemile_choices --payment-schedule statewide_standard --seed 12701 --blocks 8 --inventories 2 --landscapes 2 --parameters 2 --replicates 2 --study-workers 2
```

Use `--all-strategies` on that command to include all 24 programs.
The source determines the reference schedule, cap, acreage limit, block
seeds and scientific grid. To compare prices on that grid, run

```bash
python -m scripts.east_fork_cost_comparison outputs/funding_check --from-review outputs/fivemile_choices --plans-only
python -m scripts.east_fork_cost_comparison outputs/funding_full --from-review outputs/fivemile_choices --study-workers 2
```

The first command checks the original plans and prices both
experiments without running any annual studies. A blank evaluation source
means the new plan has no annual result yet. The second command runs the
packaged annual evaluator for programs with new treatments. Each command
starts from the original review. Both verify it before and after use.

For each block the comparison checks field orders, eligibility, placements
and payments. It preserves the rule, inventory ID, physical seed and
eligible pool when regenerating at a new price. Older reviews that used
custom field priorities cannot supply new enrollment. Use their saved
inventories for replay or [reanalyze the original outcomes](decisions.md#reuse-saved-evaluations).

## Read the results

Start with `summary.csv`. Filter to one offer rule, constraint and practice.
For example, select `uniform`, `budget`, `340` and compare the rows for
`county_standard` across the two experiments.

- **Same treatment** (`same_treatment`) keeps the original ordered
  placements, design quantities, connections and annual results. The
  reported overrun is the extra funding needed for that exact plan.
  The source inventory keeps its original booked amount and stop reason.
- **Re-enroll** (`reenroll`) uses the framework to draw whole eligible
  fields until the next one would exceed the cap. Unspent dollars remain
  in that program. No later field can jump ahead. Under `matched`, the
  independent area limit still applies. Budget balances are blank for
  these area-constrained rows.

The [FY2025 Ohio price table and source pages](../practices/costs.md)
document the three field practices. All cases except the coverage target
use the source review's public cap. Each program has a separate copy.

| Price case | What changes |
|---|---|
| `statewide_standard` | Historical public payments of $17.31, $62.85 and $24.05/ac for 329, 340 and 590. |
| `county_standard` | Brown and Clermont standard payments of $18.15, $65.91 and $25.22/ac. |
| `county_hu` | The historically underserved rates of $21.78, $79.09 and $30.27/ac apply to every participant as a sensitivity. |
| `nutrient_369` | Only the 590 payment changes from county standard to $33.14/ac. Implementation costs and response assumptions stay at the synthetic-only reference. |
| `coverage_target` | Each program receives $92,274 at county standard rates, based on 1,400 acres of cover at $65.91/ac. The separate matched acreage limit stays unchanged. |
| `gross_stress` | Gross benchmark rates rise 10% before placement rounding. County standard public payments, placements and reductions stay fixed. |

The 590 sensitivity borrows one public rate from scenario 369 and retains
scenario 370's $32.07/ac gross benchmark. A negative benchmark residual
can result. It provides no estimate of farm profit. The standalone
decision option `--nutrient-scenario 369` selects that scenario's gross
benchmark too. Net farm expense remains unknown in this comparison.

### Archive check

The historical means below come from the 16 uniform offer sequences per
practice in the archived eight-block statewide review. Fresh draws can
give different field sets even at the same seed. Each original plan exceeded
$87,990 when repriced at county standard. Re-enrollment kept all 48 plans
within the cap. These are modeled offers and hypothetical public budgets.

| CPS | Original acres | Mean county overrun, same fields | County acres after re-enrollment | Mean unused funds |
|---|---:|---:|---:|---:|
| 329 | 5,058.78 | $3,826.81 | 4,829.35 | $337.36 |
| 340 | 1,377.84 | $2,823.65 | 1,308.29 | $1,760.90 |
| 590 | 3,637.24 | $3,741.16 | 3,470.78 | $456.91 |

### Trace a result

- `accounting.csv` has one row per experiment, price case, block, rule,
  limit, CPS and inventory. `booked_usd` is the payment in the inventory.
  `public_usd` applies the selected rate. Both the public and gross
  calculations round each placement to cents before summing. Subtract
  public payment from gross cost to obtain the benchmark residual.
- `offers.csv.gz` lists each unrestricted order and the IDs available
  under each prior-use mask. The eligibility columns are sets in candidate
  order. Read `accounting.csv` for the order selected from each eligible pool.
- `reductions.csv` reports mean annual crop-source mass avoided and its
  change in kg/yr. Positive changes indicate additional removal. Use
  `change_from_source_kg_yr` to measure the effect of re-enrollment and
  `change_from_county_kg_yr` to isolate each sensitivity relative to county
  standard in the same experiment. Both experiments have identical
  reductions for a gross-only change relative to county standard.
- `annual.csv.gz` retains each evaluated physical plan's annual outcomes
  once per scientific draw, case and pollutant. Join using `block`,
  `rule`, `limit`, `cps`, `inventory` and `physical_sha256`. Read seed
  columns as strings. Count costs once per plan before joining outcomes.
  Reused observations contribute no new independent draws.
- `manifest.json` records the source manifest hash, prices, caps and file
  hashes. For a new schedule, inspect its block's `inputs/inventories/`.
  Only programs requiring evaluation appear in its study YAML files.
  The gross stress case reuses county inventories.

The full inventory digest includes the original booked prices. A separate
physical digest covers the landscape (including network connectivity) and
every ordered placement field except its payment. A new price can therefore
change the full hash while preserving the physical hash. The accounting
table distinguishes the current booking from the digest actually evaluated.
Each reused result refers to the same treatment in the same program,
block and inventory. For new treatments the comparison checks draw IDs,
map, response and evaluation seeds, failure probabilities and baseline
loads. It also checks annual results wherever an evaluation repeats a
physical plan. No pollutant response is extrapolated from acreage.
