# Optional East Fork workflows

The [three applications](../studies.md) and [other published studies](../studies.csv)
run directly. Use this page to build new inputs or compare studies.
For alternative parameter values, see the [empirical checks](../empirical/readme.md).

## Run a prepared list

From the repository root, prepare a fresh folder with the relevant
command below. Set `$root` to that folder. Each row in its `studies.csv`
gives paths relative to the folder. For ranked waterways, substitute
`ranked.csv` at the second stage. Prices use a [different list](#reprice-treatments-and-enroll-new-plans).

```powershell
$root = "outputs/balance"
Import-Csv "$root/studies.csv" | ForEach-Object {
    basin-bmp-run "$root/$($_.study)" "$root/$($_.output)"
    if ($LASTEXITCODE) { throw "Study failed $($_.study)" }
}
```

After all rows finish, repeat the preparation command with `--collect`.
Keep the checkout, inputs and manifests in place. For the [watershed controls](verification.md)
select the same subset both times. See the [evidence guide](../evidence/readme.md)
for local data gaps.

## Sources, matched inventories and delivery

Choose one group. The collector checks completed runs against the
prepared study plan.

```bash
python -m examples.east_fork.tools.cases balance outputs/balance
python -m examples.east_fork.tools.cases matched outputs/matched --pairs 24
python -m examples.east_fork.tools.cases transport outputs/transport
```

For example, the balance comparison can be completed from Bash as follows.

```bash
root=outputs/balance
while IFS=, read -r study output; do
    basin-bmp-run "$root/$study" "$root/$output" || exit 1
done < <(tail -n +2 "$root/studies.csv")
python -m examples.east_fork.tools.cases balance outputs/balance --collect
```

| Group | Design and evidence |
|---|---|
| `balance` | All six studies reuse the same first 20-placement inventory. The 18 rows in `source_balance.csv` separate gross erosion, delivered erosion, background loading and treatment. Only PLET sheet and rill erosion receives the HUC adjustment. |
| `matched` | Six studies share three saved ensembles with identical host order. The default 24 draws give 432 annual evaluations. Choose `--pairs 1` for the one-draw design or `--replay PATH/TO/inventories.json` for the original plans and booked prices. Run and collect on the same checkout. The prepared evaluations reference that checkout. |
| `transport` | Ten whole-host and 24 single-pollutant crop studies. The 480 entries in `host_impacts.csv` must reconcile to 48 outlet reductions in `evaluator.csv`. See `tile_comparison.csv` and `harsha.csv` for mixed drainage and bypass. PLET crop values are area allocations of whole-host results. See the [delivery guide](../delivery.md) for the area and tillage checks in `ef4_area.csv`. |

For background loads, run the [source studies](../science/sources/readme.md).
Check rainfall, water, nutrients and subwatershed inputs with
`python -m pytest examples/east_fork/tests/test_sources.py`. To inspect
`annual*/sources/`, supply a **new, unused** `--basetemp` folder.

Use the [four model substitutions](../science/transport/readme.md) for
practice rankings on fixed fields. See the [wetland screen](../science/wetland/readme.md)
for signed removal and pool area in `cell_screen.csv`. [Livestock](../livestock/readme.md)
has separate sources and receiving land.

## Prepare and audit the Fivemile pilot

Choose the first command for the full pilot or the second for a shorter
replay. The [nine controls](../science/controls/readme.md) provide a
69-evaluation alternative.

```bash
python -m examples.east_fork.tools.cases pilot outputs/pilot901
python -m examples.east_fork.tools.cases pilot outputs/pilot12701 --seed 12701 --inventories 2 --landscapes 2 --parameters 1 --replicates 1
```

The full pilot uses eight inventories per program, four maps, two response
profiles and two implementation repeats. The shorter grid retains all 309
units and 24 programs. To run and check the shorter version in PowerShell,
use the following commands.

```powershell
$root = "outputs/pilot12701"
Import-Csv "$root/studies.csv" | ForEach-Object {
    basin-bmp-run "$root/$($_.study)" "$root/$($_.output)"
    if ($LASTEXITCODE -ne 0) { throw "Study failed $($_.study)" }
}
python -m examples.east_fork.tools.cases pilot $root --collect
python -m examples.east_fork.tools.verify $root --replay-plans > outputs/pilot_runs.csv
```

The eight main cases reuse the same plans. Two susceptibility studies
and five diagnostic replays check those plans without adding independent
draws. The shorter pilot has 48 plans and 2,160 main pollutant rows in
`evaluations.csv`, including 144 fixed-case rows. [Trace a row](reproduction.md#trace-an-annual-result)
back to its run. Check `paired.csv` for ties and reversals, `tn_threshold.csv`
for zero mass and `susceptibility.csv` for unaffected shallow phosphorus.

## Change enrollment without editing the published studies

```bash
python -m examples.east_fork.tools.enrollment outputs/custom --area-acres 1000
python -m examples.east_fork.tools.enrollment outputs/blocks --blocks
```

The first command prepares one budget study and two matched-area and
prior-use studies. Use `--source` with a copy of `equal_budget` to change
seeds or weights. The second prepares 16 studies aligned with the
[four decision cases](../science/readme.md#four-paired-decision-cases).
[Run the list](#run-a-prepared-list) in `outputs/blocks/studies.csv`
before comparing all 24 programs.

Keep published prior-use flags for exact replay. For new seeds, use
`--redraw-masks` to draw flags from six-county proxies for each block and
inventory, or supply `--blocks --masks` with one CSV per block in order.
The matched count depends on field order. Prior-use programs draw
eligible fields under the payment cap.

## Compare paired programs

For each payment schedule, put the [four budget runs](../science/readme.md)
under `outputs/budget` in folders named `stochastic`, `combined`, `clustered`
and `susceptible`. The first command reads the last case alone. The second
also needs the 16 enrollment runs in their prepared folders, such as
`outputs/blocks/runs/block_1/stochastic_1`.

```bash
python -m examples.east_fork.tools.decisions outputs/one --budget outputs/budget --cases susceptible
python -m examples.east_fork.tools.decisions outputs/paired --budget outputs/budget --enrollment outputs/blocks/runs
```

`block_metrics.csv` pools the inventory-specific outcomes within each block
before partitioning variance. `estimates.csv` uses left minus right avoided
kg/yr. Positive favors the left practice. The standard change convention in
the case JSON has the opposite sign and the same Monte Carlo standard error.
Use `--budget-usd` only to declare the actual enrollment cap.

With all four cases and matching enrollment runs, `scores.csv` preserves ties
and regret, `pairs.csv` measures practice reversals, and `precision.csv` compares
adjacent assumptions on the same draws. `variance_shares.csv` averages
component variances before computing shares. The 24-program design adds
`enrollment.csv` for rule and prior-use contrasts. Simulation error uses
independent blocks. Omitting one response profile is a sensitivity check.

## Crop treatments and flow paths

For the published cases, go directly to [waterways](../science/waterway/readme.md),
[load and contact](../science/load_contact/readme.md) or [wetlands](../science/wetland/readme.md).
For new maps or [ten cropped fields](../practices/readme.md), choose one
sequence below. At each comment, [run the named list](#run-a-prepared-list)
before continuing.

```bash
python -m examples.east_fork.tools.cases practices outputs/crop
# Run outputs/crop/studies.csv
python -m examples.east_fork.tools.cases practices outputs/crop --collect

python -m examples.east_fork.tools.cases waterways outputs/channels --landscapes 4 --seed 901
# Run outputs/channels/studies.csv
python -m examples.east_fork.tools.cases ranked outputs/channels
# Run outputs/channels/ranked.csv
python -m examples.east_fork.tools.cases waterways outputs/channels --collect

python -m examples.east_fork.tools.cases wetland outputs/pools --landscapes 4 --seed 901
# Run outputs/pools/studies.csv
python -m examples.east_fork.tools.cases wetland outputs/pools --collect
```

| Group | How to read the results |
|---|---|
| Crops | Three ten-field studies, eight phosphorus contrasts and ten performance studies. Check `phosphorus.csv` for adverse effects and tile exposure. `stack_states.csv` records practice increments in both orders. `stacks.csv` weights 96 states into 204 comparisons. |
| Waterways | Rank after the independent runs. Reassign the same fractions by incoming mass to bound removal on each map. Compare `load_contact/load_contact.csv` with the route ledger. |
| Wetlands | Compare the four-hectare benchmark with the seven-parcel network. `paired_contact.csv` gives exposed mass divided by design mass and mean annual avoidance downstream. Check bypass in `routes.csv`. The three reporting points overlap. |

## Reprice treatments and enroll new plans

To inspect enrollment and costs alone, stop after the preparation command
with `--plans-only`. For modeled benefits run **either** full sequence
in a fresh directory.

```bash
set -e
root=outputs/fivemile_prices
python -m examples.east_fork.tools.prices "$root/inputs" --all-programs --plans-only
while IFS=$'\t' read -r source target report; do
    basin-bmp-run "$root/inputs/$source" "$root/runs/$target"
    if [ "$report" = 1 ]; then basin-bmp-report "$root/runs/$target"; fi
done < "$root/inputs/studies.tsv"
python -m examples.east_fork.tools.ledgers "$root"
python -m examples.east_fork.tools.ledgers "$root" --verify
```

The equivalent batch in PowerShell uses the same tab-separated file.

```powershell
$root = "outputs/fivemile_prices"
python -m examples.east_fork.tools.prices "$root/inputs" --all-programs --plans-only
if ($LASTEXITCODE) { throw "Preparation failed" }
Import-Csv "$root/inputs/studies.tsv" -Delimiter "`t" -Header Source,Target,Report | ForEach-Object {
    basin-bmp-run "$root/inputs/$($_.Source)" "$root/runs/$($_.Target)"
    if ($LASTEXITCODE) { throw "Study failed at $($_.Source)" }
    if ($_.Report -eq "1") {
        basin-bmp-report "$root/runs/$($_.Target)"
        if ($LASTEXITCODE) { throw "Report failed at $($_.Target)" }
    }
}
python -m examples.east_fork.tools.ledgers "$root"
if ($LASTEXITCODE) { throw "Ledger reconciliation failed" }
python -m examples.east_fork.tools.ledgers "$root" --verify
```

| Preparation option | Schedules | Programs | Studies | Annual evaluations |
|---|---:|---:|---:|---:|
| No experiment flag, funding comparison | 6 | 6 | 120 | 4,608 |
| `--nutrient-prices` | 6 | 6 | 120 | 4,608 |
| `--all-programs` | 3 | 24 | 28 | 3,840 |
| `--all-programs --independent-prices` for verification | 3 | 24 | 60 | 9,216 |

Omit `--plans-only` to skip the preview. Use `--reduced` for one quarter
of the evaluations. A single case (`--cases susceptible`) supports
inspection only. The ledger requires all four cases.

The [24-program comparison](../fivemile/costs/programs.md#shared-annual-results)
checks enrollment at each price. After running the county schedule,
only three budget-limited nutrient management programs need new
evaluations at each higher price. Unchanged plans retain their annual
effects and receive the appropriate payment for each schedule.

- `inputs/plans/accounting.csv` previews the actual selections and payments.
  With either nutrient option, `price_screen.csv.gz` checks all 793 whole-cent
  prices against unrestricted offers. These analytical expectations are
  separate from the simulated schedules. The pooled payment
  retains the unrounded ratio of $264,227 to 8,260.8 acres.
- `report/fixed_treatment.csv` reprices each county plan once and retains
  overruns. `report/reenrollment.csv` records fresh cap-constrained plans.
  Matched programs have an acreage limit. Farm costs remain unknown.
- `report/primary_tp.csv` gives avoided phosphorus for 590 minus 329 in
  kg/year. Compare with the combined `report/decisions/<schedule>/susceptible.json`
  for 329 minus 590 in change at outlet 1. Signs align because avoided mass negates change.
  `cost_effectiveness.csv` divides mean spending by mean signed avoided mass.
  Adverse draws remain in the mean. Nonpositive or negligible means have
  no ratio. Two blocks supply only one degree of freedom for error estimates.
- Add `--holdout costs.csv` to the first ledger command to score independent
  observations. Without those records validation remains pending. Use
  `--plan TP 10` on a verified experiment to project the number of fresh
  blocks for an illustrative 10 kg/year target Monte Carlo standard error.

To reprice a completed county budget study, supply its folder below.
The command preserves field order and inventory hashes, reports overruns
and skips enrollment and simulation.

```bash
python -m examples.east_fork.tools.prices outputs/repriced --fixed-study outputs/fivemile_budget
```

## Additional spatial and cost analyses

Rebuild six map layers and area tables from bundled data. Open the
GeoPackage in a GIS. Use `--review review.gpkg` for independent priority
and management polygons. Missing management data leave eligibility unknown.

```bash
python -m examples.east_fork.tools.land outputs/east_fork_landscape
python -m examples.east_fork.tools.field_costs outputs/services --draws 8192
python -m examples.east_fork.tools.field_costs outputs/services --verify
```

The [field cost comparison](../practices/field_costs.md) generates six
uniform plans by default. Add `--from-review outputs/fivemile_prices` to
the first field cost command to reuse fields from the completed price
comparison. Keep annual farm subtotals in 2026 dollars separate from
FY 2025 enrollment. Use `--jobs` for observed contractor groupings and
`--farm` for known local costs.

For capital costs, reuse completed single-site studies or generate them
with the first two commands. The seven design alternatives and 12
wetland candidates require no further annual evaluations.

```bash
basin-bmp-run examples/east_fork/science/waterway/study_full.yaml outputs/waterway
basin-bmp-run examples/east_fork/science/wetland/fivemile/study_full.yaml outputs/wetland
python -m examples.east_fork.tools.structures outputs/structures --waterway outputs/waterway --wetland outputs/wetland
python -m examples.east_fork.tools.structures outputs/structures --verify
```

Channel width and length or wetland pool area determine billable area.
Use `--pools` for measured areas, `--pool-fraction` for an assumed share
or `--capital` with the completed 2025 template for life-cycle costs.
Unknown areas, engineering costs and farm margins remain unpriced.
