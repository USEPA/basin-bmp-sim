# How much does the phosphorus ranking depend on the 590 payment?

Compare nutrient management (590) with no-till (329) at a fixed public
budget. The primary payment is **$25.22 per managed acre** for synthetic
fertilizer only. Keep no-till at $18.15/ac and cover crops at $65.91/ac.
The comparison uses the six uniform-offer programs and the four
[scientific cases](decisions.md#what-changes-across-the-four-cases).
The matched programs check that prices alone leave outcomes unchanged.
The budget programs can enroll different numbers of whole fields.
Use the [24-program comparison](programs.md) to extend the county rate
and two selected payments to area and drainage weighting.

Start with the [framework price experiment](../../science/economics.md)
using `--nutrient-prices`. Include `--plans-only` to inspect the
analytical screen at each cent before annual evaluation.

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

Only the six uniform-offer programs enter the annual comparison. The
other two proposal rules appear in the analytical check. Within each
block the framework retains the physical seed, inventory ID and
eligibility for a given rule across prices. The budget is $87,990 and
the independent matched area is 1,400 acres.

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
duplicate one observation. The ratio pools years and designs. It represents obligations per reported acre. It cannot tell
us the cost to a farm. Keep the ratio unrounded through the conversion
to dollars per hectare and round each field payment to cents.

All six cases retain the synthetic-only design, gross benchmark of
$32.07/ac, eligibility and treatment response. The $33.14 sensitivity
can produce a negative benchmark residual. Changing to a manure-inclusive
design would require separate data on manure availability, existing
operations, eligibility, loading and effectiveness.

## Read the annual results

Read `report/primary_tp.csv` for the susceptible case
and `report/practice_gaps.csv` for all cases. Select 590 as the left
practice and 329 as the right. For each block and scientific case, average
**590 minus 329** avoided TP over matched inventory, map, response and
implementation draws. A positive gap favors 590 in kg TP/yr. The
[paired decision tables](decisions.md#read-the-tables) report 329 minus
590 avoided mass in `pairs.csv`, so their sign is reversed.

In `practice_gaps.csv`, `mean_kg_yr` gives the mean across independent
block gaps. `change_mean_kg_yr` subtracts the county gap within each
block before averaging. `mcse_kg_yr` and `change_mcse_kg_yr` describe
the corresponding Monte Carlo standard errors. Pairing prices within
a block preserves covariance. A precise price effect can coexist with
an uncertain ranking. See the [precision guide](cost_precision.md) for
the direction check and sample size calculation.

Compare `clustered` (full shallow TP susceptibility) with `susceptible`
(mean 0.50) to isolate this assumption on the same spatially dependent
maps. The other cases use full susceptibility on different load designs.
See [funding outputs](funding.md#trace-a-result) for annual reductions
of all three pollutants and per-plan costs. Each schedule runs independently.
The checks cover plan prefixes, map and response seeds, implementation
seeds, failure probabilities and baseline loads. A diagnostic regression test compares
actual pathway loads, failures, efficiencies and susceptibility on fields
retained under two 590 prices. Different practices can have different
placement events.

## Analytical check

`price_screen.csv.gz` covers every cent from $25.22 to $33.14 for each
offer sequence. Each practice stops before the first unaffordable field.
The model-based [conditional expectation](../pilot/precision.md#matched-land-phosphorus-check)
uses the selected hectares, expected TP loading, pathway shares and
failure multiplier. With shallow susceptibility s, it is

```text
1.3 × 0.8875 × [(0.165 + 0.10 × s) × hectares_590 − 0.136 × hectares_329]
```

The calculation requires the published crop-only inputs and orders
independent of expected loss per hectare. The screen checks the input
version, including the crop map, strategy, unit delivery, pathways,
failure distribution and response coefficients. It rejects a changed
version or orders marked `load_dependent=True`. For a risk-based offer
correlated with actual losses, compare the native annual results directly.

These values check the assumed coefficients and enrollment, independently
of simulated outcomes. The workflow checks the screened hectares against
the booked inventories at all five whole-cent rates. The off-grid
historical ratio is evaluated at its own price.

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
