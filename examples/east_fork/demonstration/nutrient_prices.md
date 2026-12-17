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

Start with the [framework price experiment](../science/economics.md)
using `--nutrient-prices`. The workflow below adds an analytical
screen at each cent and can reuse a completed decision review.

## Compare six payments and screen the intervening prices

For a quick check, run the following from the repository root with a
fresh output directory. This builds a one-draw statewide reference and
runs the selected price cases. A single block leaves precision unknown.

```bash
python -m scripts.east_fork_cost_comparison outputs/price_check --nutrient-prices --study-workers 2
python -m scripts.east_fork_cost_comparison outputs/price_check --verify
```

For a repeated comparison, use a complete [decision review](decisions.md)
whose fields were selected by `BMPStrategy`. Run the
first command only if you need a new source. The second command screens
prices and checks the physical inventories without new annual evaluations.
The third runs the annual comparison from the same source.

```bash
python -m scripts.east_fork_decisions outputs/choices --seed 12701 --blocks 8 --payment-schedule statewide_standard --study-workers 2
python -m scripts.east_fork_cost_comparison outputs/screen --from-review outputs/choices --nutrient-prices --plans-only
python -m scripts.east_fork_cost_comparison outputs/prices --from-review outputs/choices --nutrient-prices --study-workers 2
python -m scripts.east_fork_cost_comparison outputs/prices --verify
```

A full 24-program source is also accepted. Only the six uniform programs
enter the annual comparison. The other two proposal rules appear in the
analytical check. Within each block the framework retains the physical
seed, inventory ID and eligibility for a given rule across prices.
The source determines the budget (default $87,990) and the independent
matched area (default 1,400 acres). The cost command cannot generate
new enrollment from historical reviews that used custom offer orders.
Keep the original studies for replay. Use the [archive check](archive_check.md)
to verify the earlier three-price comparison.

## What the payments represent

| Price case | Public USD/ac for 590 | Basis |
|---|---:|---|
| `county_standard` | 25.22 | FY 2025 Ohio EQIP, scenario 370 |
| `price_2800` | 28.00 | Illustrative price below the archived uniform crossing |
| `price_2864` | 28.64 | First cent with a negative mean in the archived partial-susceptibility screen |
| `price_2900` | 29.00 | Illustrative price above that crossing |
| `fivemile_ratio` | 31.985643… | $264,227 in historical obligations divided by 8,260.8 acres |
| `nutrient_369` | 33.14 | Payment borrowed from scenario 369, synthetic fertilizer plus manure |

The [Ohio schedule](../practices/costs.md) and [price table](../practices/cost_inputs.csv)
identify the gross benchmark and Brown and Clermont payment pages.
The numerator and denominator for the historical ratio come from
[Ohio EPA's November 2025 draft East Fork TMDL](https://dam.assets.ohio.gov/image/upload/v1763752472/epa.ohio.gov/Portals/35/tmdl/EFLMR-TMDL-Draft.pdf#page=125),
Table 29, HUC12 050902021102, FY 2018–23. The ratio pools years and
designs. It represents obligations per reported acre. It cannot tell
us the cost to a farm. Keep the ratio unrounded through the conversion
to dollars per hectare and round each field payment to cents.

All six cases retain the synthetic-only design, gross benchmark of
$32.07/ac, eligibility and treatment response. The $33.14 sensitivity
can produce a negative benchmark residual. Changing to a manure-inclusive
design would require separate data on manure availability, existing
operations, eligibility, loading and effectiveness.

## Read the annual results

Open `tp_contrasts.csv`. For each block and scientific case, average
**590 minus 329** avoided TP over matched inventory, map, response and
implementation draws. A positive gap favors 590 in kg TP/yr. The
decision report orders practice codes in ascending order, so its 329
minus 590 column has the opposite sign.

- `source` recovers the saved run, whose 329 payment may also differ.
  Use `county_standard` as the reference for the five price changes.
- `gap_kg_yr` is the mean across independent block gaps.
  `change_kg_yr` subtracts the county gap within each block before
  averaging. Read `tp_block_contrasts.csv` for individual blocks.
- `mcse_kg_yr` and `change_mcse_kg_yr` use the framework replication
  summary for the two paired quantities. The latter preserves covariance
  between prices. A precise price effect can coexist with an uncertain
  ranking. Extra response draws within a block do not add independent blocks.
- `direction` is a descriptive screen. Mark the ranking unresolved with
  fewer than two blocks, when the mean is within two Monte Carlo standard
  errors of zero, or when dropping one block loses or reverses the sign.
  A directional flag is conditional on the design and provides no formal
  significance test or guarantee of a material benefit.

Compare `clustered` (full shallow TP susceptibility) with `susceptible`
(mean 0.50) to isolate this assumption on the same spatially dependent
maps. The other cases use full susceptibility on different load designs.
See [funding outputs](funding.md#trace-a-result) for annual reductions
of all three pollutants and per-plan costs. Each price that requires a
new booking gets its own folder. Decisions with the same physical hash
in the same program and draw reuse the verified outcome. A changed plan
runs through the packaged annual evaluator. The checks cover plan
prefixes, map and response seeds, implementation seeds, failure
probabilities and baseline loads. A diagnostic regression test compares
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

These values check the assumed coefficients and enrollment, independently
of simulated outcomes. The workflow checks the screened hectares against
the booked inventories at all five whole-cent rates. The off-grid
historical ratio is evaluated at its own price.

`crossings.csv` reports the first strictly negative **mean signed gap**
and the range of first negative gaps across individual orders, in cents/ac.
Blank thresholds indicate no negative gap in the range. Rules share
physical seeds. Counts across rules are dependent.

## Check against the archived statewide review

The historical rankings below apply to the original offer orders.
New studies can select different fields even with the same seed.
These results use the original eight blocks, two inventories, two maps,
two response profiles and two implementation draws. Each comparison has
128 paired draws and eight independent block means. The source check
under partial susceptibility gives **+30.77 kg TP/yr** with MCSE 39.57
at statewide payments of $24.05 for 590 and $17.31 for 329.

The table uses $18.15/ac for 329 and the same $87,990 cap for each
practice. Full and partial columns show the simulated gap in kg TP/yr
with MCSE in parentheses. The last column shows the paired change in
the partial gap from $25.22/ac, also in kg TP/yr.

| 590 USD/ac | Mean 590 acres | Full gap | Partial gap | Change in partial gap |
|---|---:|---:|---:|---:|
| 25.22 | 3,471 | +106.23 (34.92) | +34.49 (34.65) | Reference |
| 28.00 | 3,116 | +66.41 (33.43) | +1.95 (33.03) | −32.54 (2.49) |
| 28.64 | 3,053 | +58.40 (32.76) | −4.50 (32.25) | −38.99 (3.07) |
| 29.00 | 3,018 | +54.29 (32.40) | −7.99 (31.95) | −42.48 (3.33) |
| 31.985643… | 2,717 | +19.58 (28.62) | −36.43 (28.86) | −70.91 (7.10) |
| 33.14 | 2,634 | +9.52 (28.27) | −45.19 (28.64) | −79.67 (7.50) |

The analytical mean under partial susceptibility first favors 329 at
$28.64/ac for uniform offers, $28.56 for area weighting and $28.59 for
drainage weighting. For uniform offers at $28.64, eight of 16 orders
favor 590. Full susceptibility yields no analytical crossing in this
range. In the annual simulation the partial gap moves substantially as
price rises, but all six partial rankings remain unresolved. These
results cannot identify a local break-even payment.

## Local records to request first

Prioritize deidentified 590 records, followed by 329 and 340. Request
program, county, fiscal year, design, producer tier, repeatable anonymous
producer and contract IDs, practice acres, obligation, payment and
completion. Separate design and tier variation from repeated participation.
Collect baseline operations, invoices, savings and yield or revenue
changes separately before estimating net farm costs.
