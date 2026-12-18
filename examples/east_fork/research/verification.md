# Verifying the East Fork studies

The four [published designs](../readme.md#four-original-controls) and a paired field
experiment answer different questions. The published designs show what
happens when each revision chooses and prices its own placements. The paired
experiment applies the same intervention to the same fields on both revisions.
In both comparisons, **benefit = no-BMP export − scenario export** at outlet
1, in kg/year. A negative benefit means an increase.

## Rerun the comparisons

Use two separate checkouts, one for each revision. Install each revision
in a separate environment and run the commands from
the root of the indicated checkout. Keep result directories outside the
checkouts. In this example, `current` and `original` are siblings. The three
directories `after`, `before` and `comparison` are new siblings of those
checkouts. Ensure that the active Python interpreter and the two
`basin-bmp-*` commands belong to the same environment.

First, in `current`, generate the common inventories and stage all four
controls. Run the studies listed in each folder using the [batch
instructions](workflows.md) before collecting either set of results.

```bash
python -m pip install -e .
python -m examples.east_fork.tools.cases controls ../after
python -m examples.east_fork.tools.cases matched ../after/matched --pairs 24
# Run both ../after/studies.csv and ../after/matched/studies.csv.
python -m examples.east_fork.tools.cases controls ../after --collect
python -m examples.east_fork.tools.cases matched ../after/matched --collect
```

In the other checkout, use the same preparation and collection steps with
`../before` in place of `../after`. Supply `--replay ../after/matched/inventories.json`
when preparing the matched grid. Both checkouts need the same tools and
compatible scientific inputs. For older software with different interfaces,
use the corresponding archived version to produce its original detailed CSVs.
Keep pricing, treatment design, identifiers and field order intact.

From the current environment, compare the verified exports.

```bash
python -m examples.east_fork.tools.archive revisions ../before ../after ../comparison
```

The [record reader](../tools/records.py) checks ordered BMP impacts and decision
counts against verified results. It preserves historical sub-cent costs.
The large detailed study uses two workers and a batch size of ten. Specify
`--study statistical_deterministic` in both control commands to prepare
and collect just the short statistical control. For a full comparison allow
3,021 evaluations per revision plus the matched experiment. Each export needs
a fresh CSV path. Use `--only matched` or `--only studies` with the revisions
command for complete exports from just one of the two grids.

## Published designs

| Export | Alternatives | Grid per alternative | TN reduction | Budget |
|---|---|---:|---:|---:|
| `full.csv` | Mixed 100, mixed 300, cover 300 | 100 × 5 × 2 | 42,000 kg/yr | $600,000 |
| `statistical_deterministic.csv` | Cover 10 and 20 | 3 × 1 × 1 | 100 kg/yr | $20,000 |
| `plet_rusle_deterministic.csv` | Cover 20 | 3 × 1 × 1 | 100 kg/yr | $20,000 |
| `plet_rusle_stochastic.csv` | Cover 20 | 3 × 2 × 2 | 100 kg/yr | $20,000 |

Each grid crosses inventory IDs, parameter sets and replicates in that
order. The two revisions share inventory seeds and evaluation coordinates.
An eligibility change can select different fields from the same seed.
Differences in these runs combine changes in the physical inventories and
the scientific calculations. Compare ranks within each row of this table.

## Reproduce the earlier cost tables

The [original fixed prices](../practices/legacy/deterministic.csv) and
[component distributions](../practices/legacy/stochastic.csv) are archived
for regression checks. Use new destinations. The first command stages
the appropriate archived table as `bmp_cost.csv` in each study copy.
The second prices all matched inventories at the archived expectations.
Neither command edits the distributed inputs.

```bash
python -m examples.east_fork.tools.cases controls ../legacy --legacy-costs --study statistical_deterministic --study plet_rusle_stochastic
python -m examples.east_fork.tools.cases matched ../legacy/matched --legacy-costs
```

Omit both `--study` options to reproduce all four designs. In the original
tables, field component values in deterministic studies match individual
stochastic fifth percentiles. Aggregate means differ, so comparing those
studies cannot isolate the effect of price variability. Retain each
reproduction directory separately from current runs. An inventory replay
always keeps the recorded prices.

## Matched field experiment

The [matched input builder](../tools/enrollment.py) uses physical base
seed 42 and scientific base seed 901. For each of 24 inventory IDs, it
uses the same ordered set of ten distinct eligible whole fields for each
alternative. The same field can occur in multiple inventories. The three
alternatives are mutually exclusive treatments of the same draw. Eligibility
reflects the example's dominant-cropland rule excluding the two animal
operation hosts. Actual field suitability requires local confirmation.

The default rates are [FY 2025 gross benchmarks](../practices/costs.md).
The legacy rates integrate each piecewise linear quantile curve using
trapezoids weighted by percentile width and add the component means.
Book each placement in cents once and reuse its cost on both revisions.

| Practice | CPS | FY 2025 USD/ha, rounded | Legacy mean USD/ha |
|---|---:|---:|---:|
| No-till | 329 | 57.01 | 64.275 |
| Cover crop | 340 | 207.07 | 163.300 |
| Nutrient management | 590 | 79.25 | 86.525 |

Every alternative uses the same 100 kg/yr TN threshold and $20,000 budget.
The experiment fixes the failure rate at zero, with one scientific seed
per inventory ID. This preserves shared no-BMP conditions within a case.
Practice-specific response streams can differ. These are 24 paired draws
per alternative. Pooling across practices would count the same fields again.

| Case | Formulations | Meaning |
|---|---|---|
| `fixed` | Both | Deterministic scientific inputs |
| `variable` | Both | Stochastic scientific inputs, including practice efficiency and animal operation assumptions |
| `mean_loads` | Statistical | Fixed inputs with aggregate background rates set to the expected stochastic rates |
| `vary_loads_only` | Statistical | Same fixed inputs, drawing only those aggregate background rates |

Only the last two cases isolate variability in background load rates. Their
expected rates are 34.5 kg TN, 2.8325 kg TP and 508.75 kg TSS per hectare
per year. Finite draws can have different sample means. The two PLET/RUSLE
input packages have different parameterizations. Matching an input mean
would generally leave different expected outputs through nonlinear processes.
The native fixed and variable contrasts therefore include differences in
both central assumptions and variability.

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
water-quality checks, including [independent hand calculations](../../../docs/bundled_models/independent_checks.md).
Use the [source and transport balance](../delivery.md) to investigate differences
in background loading, animal contributions and sediment delivery.
The default transport control retains unit delivery.

The modeled area covers 2,563 source parcels, or 38.03% of the domain,
plus illustrative animal sources. No matched external EPA PLET output
or observation series is included. For an external comparison, align the
processes and units described in the independent checks. For validation
against monitoring data, first reconcile source coverage, omitted loads,
outlet location, delivery, averaging period and the observations' spatial
and temporal support. These examples cannot establish full-watershed
predictive performance.
