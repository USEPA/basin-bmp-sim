# Re-enrollment at alternative public prices

The [input preparation command](../tools/prices.py)
writes ordinary studies. The installed framework chooses funded fields,
books payments and evaluates the plans. Preparation uses the framework's
uncapped field order to set matched counts and copies the two prior-use
scenarios from the [decision studies](readme.md). It requires no annual model results.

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

Use either flag on its own. Add `--cases susceptible` to prepare one
science case or list any subset of `stochastic combined clustered susceptible`.
For a smaller check, add `--reduced`. This retains both independent
blocks, two inventories and two crossed load maps per block, with a single
response and replicate per map. The full grid includes two responses
and two replicates. Compare schedules on the same grid. Two blocks leave
only one degree of freedom for the precision estimate.

To inspect the actual orders and public payments before running the
model, add `--plans-only`. The command also writes ordinary studies and a
`studies.tsv` list for [batch execution](economics.md). To reprice an
existing county-standard budget run without selecting fields or evaluating
the model, use a fresh destination and the completed study directory.

```bash
python -m examples.east_fork.tools.prices outputs/repriced --fixed-study outputs/base
```

## Select the right study

Each schedule has a `budget/` folder and two `enrollment/block_<number>/`
folders. For a complete report follow `studies.tsv`. The expanded comparison
runs one full budget study and four enrollment studies per scientific case
at county prices. At each higher price its `budget/changed_<case>.yaml`
runs just the three unrestricted 590 budget programs. Their parent report
shows individual estimates. The ledger's `decisions/<schedule>/<case>.json`
adds the paired comparisons with the shared 329 and 340 controls.
See [shared annual results](../fivemile/costs/programs.md#shared-annual-results).

The complete inputs remain available for individual studies like those
above. Add `--independent-prices` to `--all-programs` for a separate QA
batch with one full budget and four enrollment studies per schedule and case.

- `budget/study_<case>.yaml` runs independent replications for the three
  uniform budget strategies, or all nine budget strategies when expanded.
  Each gets its own $87,990 cap, except the $92,274 coverage target.
  Each strategy enforces the cap during generation. The same amount in
  the study analysis measures affordability of completed plans.
- `enrollment/block_<number>/study_<case>_<inventory>.yaml` uses the
  corresponding physical and scientific seeds and the original inventory
  ID, 1 or 2. Matched programs treat the same whole fields within 1,400
  acres and have no public cap. The expanded version also includes six
  prior-use programs with practice-specific eligibility and their own
  dollar caps. A common analysis budget would classify the matched
  alternatives too, so this mixed study leaves it unset.

For example, run the second inventory of the first enrollment block with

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
