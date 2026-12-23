# Verifying the East Fork studies

Did a revision change the fields selected or the benefit of treating
the same fields? The four [published designs](../readme.md#four-original-controls)
let each revision generate its own inventories. The matched comparison
replays identical fields and treatments. Benefit is untreated minus
treated export at outlet 1 (kg/yr). Negative benefit means more export.

## Rerun the comparisons

Put the two checkouts, `current` and `reference`, side by side. Install each
in its own environment. Run all commands from the indicated checkout
with its environment active. Reserve fresh sibling directories `after`,
`before` and `comparison` for results.

Start in `current`. At the comment, [run both prepared lists](workflows.md#run-a-prepared-list)
before collecting results.

```bash
python -m pip install -e .
python -m examples.east_fork.tools.cases controls ../after
python -m examples.east_fork.tools.cases matched ../after/matched --pairs 24
# Run both ../after/studies.csv and ../after/matched/studies.csv.
python -m examples.east_fork.tools.cases controls ../after --collect
python -m examples.east_fork.tools.cases matched ../after/matched --collect
```

In `reference`, repeat with `../before` in place of `../after`. Add
`--replay ../after/matched/inventories.json` when **preparing** the
matched studies to preserve field order, IDs, designs and prices.
Both revisions need compatible tools and inputs.

Back in `current`, compare the verified exports.

```bash
python -m examples.east_fork.tools.comparisons revisions ../before ../after ../comparison
```

The [reader](../tools/records.py) checks ordered impacts and decision counts.
Each revision runs 3,021 control evaluations and 432 matched evaluations.
The large detailed control uses two workers and batches of ten. For a
short preparation and collection check, add `--study statistical_deterministic`
to both control commands. The full comparison accepts `--only matched` or
`--only studies` to select one set of exports.

## Published designs

| Export | Alternatives | Grid per alternative | TN reduction | Budget |
|---|---|---:|---:|---:|
| `full.csv` | Mixed 100, mixed 300, cover 300 | 100 × 5 × 2 | 42,000 kg/yr | $600,000 |
| `statistical_deterministic.csv` | Cover 10 and 20 | 3 × 1 × 1 | 100 kg/yr | $20,000 |
| `plet_rusle_deterministic.csv` | Cover 20 | 3 × 1 × 1 | 100 kg/yr | $20,000 |
| `plet_rusle_stochastic.csv` | Cover 20 | 3 × 2 × 2 | 100 kg/yr | $20,000 |

Each grid lists inventory IDs × parameter sets × replicates. The revisions
share seeds. Eligibility changes can still select different fields.
Compare ranks within each row.

## Matched field experiment

The [builder](../tools/enrollment.py) uses seed 42 for placements and
901 for scientific inputs. Each of 24 draws selects ten distinct whole
fields from [2,433 eligible parcels](../eligibility.md). Fields can recur
across draws. Verify local suitability before applying this screen.

Each practice uses the same ten fields separately. Book each placement
in cents at [FY 2025 gross prices](../practices/costs.md) and carry
that cost across revisions.

| Practice | CPS | FY 2025 USD/ha, rounded |
|---|---:|---:|
| No-till | 329 | 57.01 |
| Cover crop | 340 | 207.07 |
| Nutrient management | 590 | 79.25 |

All alternatives use a 100 kg/yr TN threshold, a $20,000 budget and zero
failure. Within a case each inventory shares one baseline seed, though
practice responses can differ. Count the 24 paired draws once.

| Case | Formulations | Meaning |
|---|---|---|
| `fixed` | Both | Deterministic scientific inputs |
| `variable` | Both | Stochastic scientific inputs, including field loading and any variable practice efficiencies |
| `mean_loads` | Statistical | Fixed inputs with aggregate background rates set to the expected stochastic rates |
| `vary_loads_only` | Statistical | Same fixed inputs, drawing only those aggregate background rates |

Only the last two cases isolate variability in rates. Both expect 34.5 kg
TN, 2.8325 kg TP and 508.75 kg TSS per hectare per year. Sample means can
differ. PLET/RUSLE also changes central inputs, and nonlinear responses
can yield different mean outputs even at equal mean inputs.

## Reading the comparison files

Each alternative in `study_comparison.csv` or `matched_comparison.csv`
has three rows. `change` means after minus before. Target, budget and design
counts are labels repeated on all rows. For matched data, the reader verifies
the inventory hashes and fields against the saved inventories. It also checks
that each intervention shares its no-BMP control with the other practices.
Retain the raw CSVs as text when moving them between systems. Spreadsheet
programs can round long integer seeds.

- `placements`, `unique_area_ha`, `placement_area_ha` and `cost_usd` are
  means over physical inventories, counting each once. The first area counts
  a treated host once. The second counts it for every placement.
- TN, TP and TSS columns contain mean annual baseline, scenario and paired
  reduction. The sample SD describes the spread across evaluations. The
  change row omits SD. These are delivered reductions after all interactions.
- `target`, `affordable` and `joint` count evaluations meeting the TN threshold,
  staying within budget and satisfying both conditions, respectively.
  Estimates are fractions. A change of 0.01 is one percentage point.
- [Monte Carlo precision](monte_carlo.md) uses whole inventories and shared
  parameter draws. Change rows resample paired indicator differences.
  Blank precision fields indicate insufficient variation or too few draws
  for the stated procedure. All hits or all misses leave uncertainty unresolved.
- Ranks order mean TN benefit, target probability and joint probability
  separately within each formulation and case. Higher values come first.
  Ties share a rank. Negative rank changes indicate improvement. Single-strategy
  studies have no rank. Observed rank changes are descriptive.

## What these checks establish

Run `python -m pytest tests scripts` for regression, documentation and
[hand calculations](../../../docs/bundled_models/independent_checks.md).
The [source balance](../delivery.md) separates loads, treatment and
sediment delivery. The default transport control assumes unit delivery.

These studies cover 2,563 parcels (38.03% of the watershed). [Livestock](../livestock/readme.md)
uses separate inputs. Independent PLET replication requires matched
processes and units. Validation at a station also requires corresponding
source coverage, missing loads, delivery, outlet, period and measurements.
The revision comparison alone cannot establish predictive performance.
