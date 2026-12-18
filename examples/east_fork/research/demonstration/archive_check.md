# Verify the original Fivemile cost comparison

The [archive check](../../tools/archive.py) answers
one question. Do the saved annual model results and the payments on the
same fields reproduce the published phosphorus differences and public
cost per kilogram? It reads completed runs and adds no simulations to
the evidence.

## Run the check

Put the three original deliveries together in a directory such as
`archives/` beside the repository root. Use the original ZIPs with these
names. The script checks their SHA-256 hashes before reading any results.

| File | Evidence used |
|---|---|
| `east_fork_cost_06a_results.zip` | Retained inventories, signed outlet changes, price schedules and re-enrollment accounts |
| `east_fork_cost_06b_results.zip` | Nine reported primary TP gaps and their Monte Carlo standard errors |
| `east_fork_cost_06c_results.zip` | 864 reported public cost ratios |

The [archived field orders](../../demonstration/archived_orders.csv) contain the first four
columns of `review/offers.csv.gz` from Cost 06a. Regression tests use
these 48 recorded orders to check acreage, payments and the analytical
price screen. Fresh studies generate their own field orders.

Run from the repository root after installation. Choose a fresh output
directory. The ZIPs remain unchanged. The framework reads temporary
copies of one run at a time.

```bash
python -m examples.east_fork.tools.archive cost outputs/frozen_check --archives ../archives
```

- `primary_tp.csv` compares 590 with 329 at the same public budget under
  partial shallow TP susceptibility. Positive differences in avoided
  kg/yr favor nutrient management. Three schedules and three offer rules
  give nine comparisons.
- `public_cost_ratios.csv` compares 24 programs × three schedules × four
  scientific cases × three pollutants. The same payment can support
  several pollutant outcomes. Count it once per plan.
- `archive_sha256.txt` names the exact files checked.

In both tables, `archived_` marks the historical reference columns.
Each `difference_` column gives the reconstructed value less the
reference. Every comparison must agree within 1e-9 in its own units.

## How to interpret a match

The 960 retained runs contain 15,360 annual evaluations. A common
treatment can supply an endpoint to several payment schedules. The
check verifies the evaluated inventory identity and reconciles each
re-enrolled public payment against the placement quantities at the
applicable rate, rounding each placement to cents. It excludes the
fixed-treatment repricing rows from the [cost ratios](cost_report.md).

The check takes the negative of the retained change at outlet 1 so
adverse responses remain negative. It averages paired outcomes within
each of eight blocks. For TP it computes the standard error from the
eight differences of block means. For public cost it divides mean
payment by mean signed reduction. Both calculations are independent
cross-checks of the archived reports.

The original nine TP differences were all unresolved under the
[precision analysis](cost_precision.md). Reproducing those results
does not improve precision. Keep a newly generated experiment in a
separate output directory and report its own estimates and uncertainty.
