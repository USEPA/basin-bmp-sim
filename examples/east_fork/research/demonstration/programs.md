# How far does the same budget go under different offer rules?

The Fivemile comparison holds public funding fixed and changes which
fields receive offers first. Each alternative has its own $87,990 cap or
a separate 1,400-acre limit by default. The land and money in different
alternatives overlap. Compare them side by side and never add them up.

Start with the [nine budget programs](../../equal_budget/readme.md) or run
the [framework comparison](../../science/economics.md) with `--all-programs`
for the full grid and retained result tables. The framework's
`BMPStrategy` generates new enrollment.

## The 24 alternatives

Each of three offer rules produces eight alternatives. Each inventory
uses the same seed at every price. Uniform offers give every eligible unit
the same initial chance. Area weighting favors larger cropped units.
Drainage weighting averages the crop-area and mapped tile-area shares.
Neither weighted rule uses the simulated pollutant loads.

| Constraint | Eligible practice choices per rule | How fields enter |
|---|---|---|
| Matched area | No-till 329, cover crop 340, nutrient management 590 | All three treat the same whole fields up to the acreage limit. |
| Public budget | 329, 340, 590 | Each practice uses its own payment per acre and the common dollar cap. |
| Public budget with prior use | 329, 340 | Restrict eligibility before drawing fields under the public cap. |

The prior-use masks use [regional proxies](../pilot/land.md) and stay
fixed across rules and prices within an inventory. There is no prior-use
alternative for 590. The eligible pool can yield a different order from
the unrestricted draw even with the same seed. If an eligible field
would exceed a limit, enrollment stops. The program cannot substitute
a smaller field farther down the list.

## Run and verify

From the repository root with the package installed, choose a fresh
directory. Prepare all three price schedules and preview enrollment.

```bash
python -m examples.east_fork.tools.prices outputs/programs/inputs --all-programs --plans-only
```

Review `inputs/plans/accounting.csv` and the analytical price screen.
The preview performs no annual evaluations. To continue, run every row
of `inputs/studies.tsv` as shown in the [workflow guide](../workflows.md),
using `outputs/programs` as the experiment root. This design uses 60
native studies and 9,216 annual evaluations.

```bash
python -m examples.east_fork.tools.ledgers outputs/programs
python -m examples.east_fork.tools.ledgers outputs/programs --verify
```

The archived launcher could expand a six-program review into a
24-program county reference using the same budget, acreage cap and
scientific draws. It stored the original `source_design` and county
`design` separately. Historical reviews based on custom field priorities
support replay of the original inventories and [read-only checks](archive_check.md).
Keep historical and freshly generated estimates separate.

## Which prices change?

Start from the [FY 2025 county payments](../../practices/costs.md). The
[earlier price screen](nutrient_prices.md) identified two useful tests.
At **$28.64/ac**, the archived conditional mean first favored no-till
under uniform offers and partial shallow phosphorus susceptibility.
**$33.14/ac** tests the higher payment from scenario 369. Both replace only
the **$25.22/ac** nutrient management payment. They keep scenario 370's
synthetic-only treatment and $32.07/ac resource benchmark. The 329 and
340 payments stay at $18.15/ac and $65.91/ac, respectively.

With 24 programs and three schedules, expect **72 enrollment summaries**.
Only the three unrestricted budget programs for 590 can change fields.
Repricing a fixed county treatment can exceed the cap. Re-enrollment
must stay within it. Matched area and prior-use alternatives act as
checks on changes outside the intended comparison.

## Read the outputs

For the current experiment, start in `report/`. Compare
`fixed_treatment.csv` with `reenrollment.csv`, then use `practice_gaps.csv`
and `primary_tp.csv` for paired effects. Keep `annual.csv.gz` and
`block_means.csv` for independent checks. The analytical price screen is
under `inputs/plans/` when prepared with `--plans-only`.

### Historical file guide

The archived Cost 06a comparison used these names and shared results
across schedules when treatments and draws were identical.

- Start with `programs.csv`. Each row summarizes the re-enrolled plans
  for one schedule, rule, limit and practice. `exhausted_eligible`
  counts plans that used every eligible field. `stopped_at_budget` and
  `stopped_at_area` count plans that could not fit the next one.
  A blank dollar balance indicates an area constraint.
- `accounting.csv` and `summary.csv` include both fixed county treatment
  and re-enrollment. Use `offers.csv.gz` for the three unrestricted field
  orders and the two eligibility masks. A benchmark residual is gross cost
  less payment. Estimating net farm cost requires more evidence.
- `reductions.csv` gives mean avoided TN, TP and TSS in kg/yr at the crop
  source under each of the [four scientific cases](decisions.md#what-changes-across-the-four-cases).
  Here the fixed source is the county program. Positive avoided mass means
  lower export. Keep the four scientific cases separate.
- `program_blocks.csv` keeps one mean per independent block, schedule,
  program, scientific case and pollutant for re-enrollment. The paired
  change subtracts the corresponding county mean in the same block.
  Different offer rules share draws. Counting each price, rule or
  pollutant as an independent repeat would overstate precision.
- `annual.csv.gz` retains a single set of results for each distinct
  physical treatment and draw within a program. Match it to the ledger
  by block, inventory, rule, limit, CPS and physical hash. Check
  `evaluated_inventory_sha256` against the annual inventory hash. Use
  the ledger for the applied payment when an outcome is reused.
- `price_screen.csv.gz` and `crossings.csv` report conditional analytical
  calculations. For each rule the command checks the selected 329 and
  590 budget acreages against actual enrollment. These calculations
  provide no additional independent simulations.

Use the saved annual results to [check ranking uncertainty and plan
a fresh run](cost_precision.md). The analysis separates the gap between
practices from the effect of changing a payment.
Field-level paired checks are in the [diagnostic test](../../tests/test_prices.py).
