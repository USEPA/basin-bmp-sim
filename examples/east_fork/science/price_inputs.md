# Re-enrollment at alternative public prices

Use [price preparation](../tools/prices.py) to test which fields a program
can afford at a new payment. It writes studies using uncapped field order
for matched counts and [existing prior-use scenarios](readme.md).
The framework then selects, prices and evaluates the funded fields.

## Run a price comparison

From the repository root, choose fresh directories. These commands prepare
the full 24-program comparison and run one of its annual cases for the
county reference and a higher nutrient management payment.

```bash
python -m examples.east_fork.tools.prices outputs/prices --all-programs
basin-bmp-run outputs/prices/county_standard/budget/study_susceptible.yaml outputs/base
basin-bmp-report outputs/base
basin-bmp-run outputs/prices/price_2864/budget/study_susceptible.yaml outputs/higher
basin-bmp-report outputs/higher
basin-bmp-report outputs/higher/replications/1
```

Read the two parent reports for paired estimates across blocks. The
individual block report also gives affordability and target outcomes.
A positive TP change difference for 329 on the left and 590 on the right
means 590 avoided more phosphorus. A price change can alter the number
of fields enrolled by 590 without changing its response coefficients.

| Preparation option | Payment and funding assumptions | Programs per schedule |
|---|---|---:|
| Default | [Six funding cases](../fivemile/costs/funding.md), including higher assistance, a coverage target and gross cost stress | 6 |
| `--nutrient-prices` | [Six nutrient management payments](../fivemile/costs/nutrient_prices.md) with county payments for the other two practices | 6 |
| `--all-programs` | [Three schedules](../fivemile/costs/programs.md) with 590 payments of $25.22, $28.64 and $33.14 per acre | 24 |

Use one experiment option per run. Other controls are optional.

- `--cases susceptible` selects one case. List any subset of
  `stochastic combined clustered susceptible` for individual studies.
  The [batch ledger](economics.md) requires all four.
- `--reduced` keeps two blocks, two inventories and two maps per block
  with one response and repeat per map instead of two each. Compare
  schedules on the same grid. Two blocks leave one degree of freedom.
- `--plans-only` adds an enrollment preview to the usual studies and
  `studies.tsv`. It performs no annual evaluations.
- Use `--fixed-study` separately to reprice an existing county budget
  run without selecting or evaluating new fields.

```bash
python -m examples.east_fork.tools.prices outputs/repriced --fixed-study outputs/base
```

## Select the right study

Follow `studies.tsv` for the complete report. The expanded comparison
runs one full budget study and four enrollment studies per county case.
Higher prices use `budget/changed_<case>.yaml` for the three unrestricted
590 budget programs. Read `report/decisions/<schedule>/<case>.json`
for paired comparisons with [shared 329 and 340 controls](../fivemile/costs/programs.md#shared-annual-results).
Add `--independent-prices` to `--all-programs` to rerun every schedule.

For individual runs, all schedules include the following inputs.

- `budget/study_<case>.yaml` replicates three uniform strategies or nine
  expanded strategies. Each enforces its own $87,990 cap ($92,274 for
  the coverage target). The analysis checks completed plans at that cap.
- `enrollment/block_<number>/study_<case>_<inventory>.yaml` preserves
  seeds and inventory ID 1 or 2. Matched programs share whole fields
  within 1,400 acres and have no public cap. Expanded runs add six
  prior-use programs with individual dollar caps. A shared analysis
  budget would also classify the matched plans, so it stays unset.

For example, run the second inventory in block 1.

```bash
basin-bmp-run outputs/prices/price_2864/enrollment/block_1/study_susceptible_2.yaml outputs/higher_b1_i2
basin-bmp-report outputs/higher_b1_i2
```

Keep each prepared study folder with its relative assets. The budget and
enrollment studies share the block's physical root, map levels and
evaluation seed. Enrollment studies already encode block-specific acreage
counts and masks. Adding another replication layer would invalidate that
pairing.

## Check the accounts

The price index in `rates.json` records payment, gross resource and cap
assumptions. Each `payments.csv` contains only public dollars per acre.
The framework converts the rate to dollars per hectare and rounds each
placement to cents. For the pooled payment, retain the ratio
$264,227 / 8,260.8 acres through input preparation. The gross stress
factor changes accounting alone. The $33.14 sensitivity keeps the
synthetic-only treatment and $32.07/ac resource benchmark.

A fixed-treatment ledger asks what it costs to pay for the original
fields under the alternative schedule. The studies here answer how many
fields a fresh program can afford. Use the signed avoided export of the
re-enrolled plans for [cost per kilogram](../fivemile/costs/cost_report.md).
