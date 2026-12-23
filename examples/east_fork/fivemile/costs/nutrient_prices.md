# How much does the phosphorus ranking depend on the 590 payment?

How much more phosphorus does nutrient management (590) avoid than
no-till (329) when each has $87,990? A higher payment can fund fewer
whole fields. The matched programs hold acreage fixed as a check.
The reference pays $25.22/ac for synthetic fertilizer management.
No-till stays at $18.15/ac and cover crops at $65.91/ac.

Run the [price experiment](../../science/economics.md) with
`--nutrient-prices` for uniform offers under [four scientific cases](decisions.md#what-changes-across-the-four-cases).
The [24-program comparison](programs.md) adds area and drainage weighting
at three prices.

## Compare six payments and screen the intervening prices

From the repository root, prepare ordinary study inputs and the price
screen in a fresh experiment folder.

```bash
python -m examples.east_fork.tools.prices outputs/prices/inputs --nutrient-prices --plans-only
```

Inspect `inputs/plans/price_screen.csv.gz` and `inputs/plans/crossings.csv`.
Follow the [batch instructions](../../research/workflows.md) using `outputs/prices` as
the experiment root. After all 120 studies and their required budget
reports are complete, reconcile and verify the results.

```bash
python -m examples.east_fork.tools.ledgers outputs/prices
python -m examples.east_fork.tools.ledgers outputs/prices --verify
```

All six uniform programs have an $87,990 cap or a 1,400-acre limit. Inventory IDs, seeds and eligibility stay fixed
across prices. The analytical screen also covers the two weighted rules.

## What the payments represent

| Price case | Public USD/ac for 590 | Basis |
|---|---:|---|
| `county_standard` | 25.22 | FY 2025 Ohio EQIP, scenario 370 |
| `price_2800` | 28.00 | Illustrative payment below $28.64 |
| `price_2864` | 28.64 | Intermediate payment shared with the 24-program comparison |
| `price_2900` | 29.00 | Illustrative payment above $28.64 |
| `fivemile_ratio` | 31.985643… | $264,227 in historical obligations divided by 8,260.8 acres |
| `nutrient_369` | 33.14 | Payment borrowed from scenario 369, synthetic fertilizer plus manure |

The [Ohio schedule](../../practices/costs.md) and [price table](../../practices/cost_inputs.csv)
identify the gross benchmark and Brown and Clermont payment pages.
The numerator and denominator for the historical ratio come from
[Ohio EPA's October 2026 final East Fork TMDL](https://dam.assets.ohio.gov/image/upload/epa.ohio.gov/Portals/35/tmdl/2026/Final_East_Fork_Little_Miami_River_TMDL_Report.pdf#page=115),
Table 30, HUC12 050902021102. Its FY 2018–23 label conflicts with the
text's four fiscal years. [The draft and final values](../../empirical/fivemile/obligation_windows.csv)
duplicate one observation. This pooled ratio describes obligations per
reported acre. Actual farm cost remains unknown. Keep the ratio unrounded through the conversion
to dollars per hectare and round each field payment to cents.

All six cases retain the synthetic-only design, gross benchmark of
$32.07/ac, eligibility and treatment response. The $33.14 sensitivity
can produce a negative benchmark residual. Changing to a manure-inclusive
design would require separate data on manure availability, existing
operations, eligibility, loading and effectiveness.

## Read the annual results

In `report/primary_tp.csv` (susceptible case) or `report/practice_gaps.csv`
(all cases), select 590 on the left and 329 on the right.
**Positive means 590 avoids more TP** at the crop source. The
[decision tables](decisions.md#read-the-tables) use the opposite order in
`pairs.csv`.

`mean_kg_yr` averages the paired 590 minus 329 gaps across blocks.
`change_mean_kg_yr` first subtracts each block's county gap.
Compare `mcse_kg_yr` and `change_mcse_kg_yr` for their Monte Carlo
standard errors. Pairing can resolve a price effect even when the
winner remains uncertain. See the [precision guide](cost_precision.md).

Compare `clustered` (full shallow TP susceptibility) with `susceptible`
(mean 0.50) on the same spatially dependent maps. Other cases assume
full susceptibility on different maps. Each payment runs separately
with paired seeds. Checks compare order, seeds, failure probabilities
and baseline loads. A regression test also checks pathway loads,
failures, effects and susceptibility on fields shared by two 590 prices.
Trace costs and reductions in the [funding outputs](funding.md#trace-a-result).

## Analytical check

`price_screen.csv.gz` covers every cent from $25.22 to $33.14 for each
offer sequence. Each practice stops before the first unaffordable field.
The model-based [conditional expectation](../pilot/precision.md#matched-land-phosphorus-check)
uses the selected hectares, expected TP loading, pathway shares and
failure multiplier. With shallow susceptibility s, it is

```text
1.3 × 0.8875 × [(0.165 + 0.10 × s) × hectares_590 − 0.136 × hectares_329]
```

The screen requires the published crop map, strategy, unit delivery,
pathways, failures, coefficients and field orders independent of expected
loss per hectare. It rejects changed inputs and `load_dependent=True`.
For offers correlated with actual losses, compare annual model results.

The workflow checks selected hectares against booked inventories at the
five whole-cent prices and evaluates the historical ratio separately.

`crossings.csv` reports the first strictly negative **mean signed gap**
and the range of first negative gaps across individual orders, in cents/ac.
Blank thresholds indicate no negative gap in the range. Rules share
physical seeds. Counts across rules are dependent. Recalculate crossings
for each new set of field orders.

## Local records to request first

Prioritize deidentified 590 records, followed by 329 and 340. Request
program, county, fiscal year, design, producer tier, repeatable anonymous
producer and contract IDs, practice acres, obligation, payment and
completion. Separate design and tier variation from repeated participation.
Collect baseline operations, invoices, savings and yield or revenue
changes separately before estimating net farm costs.
