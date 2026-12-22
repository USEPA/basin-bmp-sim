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

The prior-use masks use
[regional proxies](../pilot/readme.md#d24-and-d26--how-a-plan-is-built)
and stay fixed across rules and prices within an inventory. There is no prior-use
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
of `inputs/studies.tsv` as shown in the [workflow guide](../../research/workflows.md),
using `outputs/programs` as the experiment root. This design uses 28
native studies and 3,840 annual evaluations.

```bash
python -m examples.east_fork.tools.ledgers outputs/programs
python -m examples.east_fork.tools.ledgers outputs/programs --verify
```

## Shared annual results

The county reference evaluates all 24 programs. Only the three capped
590 programs can change enrolled land at the two higher payments. The
batch runs those three again at each price. This produces 30 programs
across the schedules × 4 scientific cases × 2 blocks × 2 inventories ×
2 maps × 2 response profiles × 2 repeats. It saves 5,376 annual calls.
The ledger still covers all 72 price and program combinations.

Before reusing a result, the ledger checks the scientific files, eligibility,
seed settings and the native generator's ordered placements, including
landscape, physical design, connections and treated fractions. It checks
the realized map, response, inventory and evaluation seeds across cases
and prices. A mismatch stops reporting. Compare `evaluated_public_usd`
with `public_usd` in `annual.csv.gz` for matched 590. Its area is fixed,
so a different payment changes only the account. The county run hash
and evaluated inventory hash identify the original response. The
re-enrollment ledger records the target schedule's inventory.

For an independent check, use `--all-programs --independent-prices` in
a new experiment. This runs 60 studies and 9,216 annual evaluations.
Compare outcomes and ledgers by case, block, rule, constraint, practice,
inventory, parameter set, repeat and pollutant. Expect source paths and
evaluated payment identifiers to differ. Reused results contribute no
new independent draws.

## Which prices change?

Start from the [FY 2025 county payments](../../practices/costs.md).
Use **$28.64/ac** as an intermediate [590 payment](nutrient_prices.md).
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

Start in `report/`. Each row in `programs.csv` summarizes one schedule,
rule, constraint and practice. Check `changed_plans` against the county
reference. The columns `exhausted_eligible`, `stopped_at_budget` and
`stopped_at_area` distinguish the three reasons for ending enrollment.

- Compare the [two payment ledgers](funding.md#trace-a-result) to see
  how many fields were retained and how much funding was used.
- Use `enrollment_comparisons.csv` to compare the offer rules or the
  effect of excluding prior users within a practice.
- Read `primary_tp.csv` for the nine nutrient management versus no-till
  budget comparisons under partial shallow phosphorus susceptibility.
  For all [four scientific cases](decisions.md#what-changes-across-the-four-cases)
  and all pollutants, read `practice_gaps.csv`.
- Check each [cost per kilogram](cost_report.md) against the independent
  block means in `block_means.csv`. Trace individual outcomes to
  `annual.csv.gz`. Positive avoided mass means lower crop-source export.
- When using `--plans-only`, inspect `inputs/plans/price_screen.csv.gz`
  and `inputs/plans/crossings.csv` for the analytical price screen.
  These calculations add no independent model evaluations.

Use the saved annual results to [check ranking uncertainty and plan
a fresh run](cost_precision.md). The analysis separates the gap between
practices from the effect of changing a payment.
Field-level paired checks are in the [diagnostic test](../../tests/test_prices.py).
