# Optional East Fork workflows

The [four introductory studies](../studies.md), [77 research studies](studies.csv)
and [20 empirical cases](../empirical/readme.md) run with the installed framework. Use these tools only for new designs, independent checks or
comparisons that span multiple studies. Work at the repository root after
installation. The commands write inputs or inspect verified results.
Use `basin-bmp-run` for each simulation and `basin-bmp-report` for standard
study analysis. Keep historical outputs and fresh runs separate.

## Run a prepared list

For a case builder, set the folder below to the directory containing its
`studies.csv`. The second waterway stage uses `ranked.csv` instead.
For payment experiments use the separate tab-delimited workflow below.

```powershell
$root = "outputs/balance"
Import-Csv "$root/studies.csv" | ForEach-Object {
    basin-bmp-run "$root/$($_.study)" "$root/$($_.output)"
    if ($LASTEXITCODE) { throw "Study failed $($_.study)" }
}
```

Do not move or edit inputs between stages. Prepare in a fresh directory,
keep the original study and run manifests and use the same checkout for
collection. Add `--collect` to the case command after execution.
For [detailed watershed controls](verification.md), request the same
subset for preparation and collection. The [evidence guide](../evidence/readme.md)
records assumptions and local data gaps.

## Sources, matched inventories and delivery

All paths below assume the repository root. Use a fresh directory for each comparison.
Prepare only the groups needed, then run each row in that group's `studies.csv` with
`basin-bmp-run`. Both columns are relative to the directory containing the list.
Once every study is complete, repeat the preparation command with `--collect`.
Keep the prepared inputs in their run locations until collection. The reader checks
the completed manifest and the framework's current plan before using those inputs.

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
| `balance` | All six studies reuse the same first 20-placement inventory. The 18 rows in `source_balance.csv` separate gross erosion, delivered erosion, animal sources and treatment. Only PLET sheet and rill erosion receives the HUC adjustment. |
| `matched` | Six studies share three saved ensembles with identical host order. The default 24 draws give 432 annual evaluations. Choose `--pairs 1` for the one-draw design, `--legacy-costs` for the archived expected rates, or `--replay PATH/TO/inventories.json` for the original plans and booked prices. Run and collect on the same checkout. The prepared evaluations reference that checkout. |
| `transport` | Ten whole-host and 24 single-pollutant crop studies. The 480 entries in `host_impacts.csv` must reconcile to 48 outlet reductions in `evaluator.csv`. See `tile_comparison.csv` and `harsha.csv` for mixed drainage and bypass. PLET crop values are area allocations of whole-host results. |

For the five untreated source cases, follow the [source study list](../science/sources/readme.md).
Independent water, livestock, rainfall and HUC decompositions are tested with
`python -m pytest examples/east_fork/tests/test_sources.py`. To retain those temporary
tables for inspection, provide pytest with a **new, unused** `--basetemp` directory
and inspect its `annual*/sources/` subdirectory. The control still represents 2,563
parcels over 38.03% of the watershed.

For the four original model substitutions run each `examples/east_fork/science/transport/study_CASE.yaml`
under a common output directory with subdirectory `CASE`. Pass that directory as a
`pathlib.Path` to `examples.east_fork.tools.delivery.read_model_comparison` for ranked
signed differences. Positive avoided mass equals the negative of framework change.

## Prepare and audit the Fivemile pilot

The nine published load controls use a subset of programs and 69 annual evaluations. To reproduce the complete pilot, start in the repository root. Each command below prepares a separate set of plans and ordinary studies.

```bash
python -m examples.east_fork.tools.cases pilot outputs/pilot901
python -m examples.east_fork.tools.cases pilot outputs/pilot12701 --seed 12701 --inventories 2 --landscapes 2 --parameters 1 --replicates 1
```

The first command uses eight inventories, four load maps, two response profiles and two implementation replicates. The second preserves all 309 units and 24 programs on a shorter grid. Run every row of the chosen `studies.csv` with both paths relative to its parent directory. For example, in PowerShell, use the shorter grid.

```powershell
$root = "outputs/pilot12701"
Import-Csv "$root/studies.csv" | ForEach-Object {
    basin-bmp-run "$root/$($_.study)" "$root/$($_.output)"
    if ($LASTEXITCODE -ne 0) { throw "Study failed $($_.study)" }
}
python -m examples.east_fork.tools.cases pilot $root --collect
python -m examples.east_fork.tools.verify $root --replay-plans > outputs/pilot_runs.csv
```

The eight main cases share saved physical plans. Two susceptibility studies and five diagnostic replays check the same plans and maps. Run waterway and ranked-contact experiments separately. The shorter pilot produces 48 plans, 144 fixed-case pollutant rows and 2,160 rows across all eight main cases in `evaluations.csv`. The additional replays supply no extra independent draws. Match `run_manifest_sha256`, `inventory_sha256`, inventory ID, parameter set, replicate, pollutant and outlet 1 to the detailed records. Avoided kg/yr equals baseline minus scenario. Use `paired.csv` for signed differences, ties and reversals. Inspect `tn_threshold.csv` for zero-mass flags and `susceptibility.csv` for unaffected shallow phosphorus.

## Change enrollment without editing the published studies

```bash
python -m examples.east_fork.tools.enrollment outputs/custom --area-acres 1000
python -m examples.east_fork.tools.enrollment outputs/blocks --blocks
```

The first command creates the budget study and two studies with inventory-specific counts and masks. Supply `--source` with an edited copy of `equal_budget` to change the base seed or weights. The second command uses the four published decision studies' common replication schedule and emits 16 inventory-specific enrollment studies. Run their `studies.csv` in the same way. Use `outputs/blocks/runs` as the enrollment directory for the decision comparison with the four replicated budget outputs.

For an exact replay, retain the published masks. For new physical roots, add `--redraw-masks` to sample fresh prior-use flags from the six-county proxies for each block and inventory. Alternatively pass one `--masks` list of CSVs in block order. The generator determines whole-field order before applying a matched count. Prior-use programs redraw from eligible fields under the payment cap. Keep historical offers filtered after selection separate.

## Compare paired programs

Use separate completed studies for each payment schedule. The four budget
outputs go in `outputs/budget/{stochastic,combined,clustered,susceptible}`.
For the 24-program comparison, also run the 16 prepared enrollment studies.
Use `outputs/enrollment/block_1/stochastic_1` for the first inventory, then
substitute each independent block, case and original inventory ID.

```bash
python -m examples.east_fork.tools.decisions outputs/one --budget outputs/budget --cases susceptible
python -m examples.east_fork.tools.decisions outputs/paired --budget outputs/budget --enrollment outputs/enrollment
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

To check an archived decision review, use `python -m examples.east_fork.tools.decisions
outputs/old --verify`. Rebuild only its tables with `python -m
examples.east_fork.tools.decisions outputs/review --from-review outputs/old`.

## Crop treatments and flow paths

The reference [waterway](../science/waterway/readme.md), [load and contact](../science/load_contact/readme.md) and [wetland](../science/wetland/readme.md) studies run directly. For new maps or for the [ten cropped fields](../practices/readme.md), use the commands below from the repository root. In each output directory, run every study in the indicated CSV with `basin-bmp-run` before the next step. Paths in each list are relative to its directory.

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

- The crop grid has three ten-field studies, eight signed phosphorus contrasts and ten studies of conditional performance. Check `phosphorus.csv` for tile exposure and adverse effects. `stack_states.csv` records the actual increments in both orders on the first field. `stacks.csv` weights the resulting 96 state rows into 204 comparisons. Positive avoided mass equals baseline minus scenario.
- Rank only after the independent map results are available. Each ranked study reassigns the same fractions by incoming design mass. The extremes bound removal on their own map. Compare `load_contact/load_contact.csv` with its route ledger.
- The wetland preparation rebuilds both the four-hectare benchmark and the seven-parcel Fivemile network. `paired_contact.csv` divides total exposed mass by total design mass and reports mean annual mass avoided at the lower outlet. The upper, host and lower points overlap. Do not add their exports. Use `routes.csv` to check the indirect source and the disconnected branch.

## Reprice treatments and enroll new plans

Use a fresh experiment folder. Run these commands from the repository root
after installing the package. The first command prepares native studies
and an optional preview of both ledgers. It makes no annual evaluations.
For prices alone, stop after that command.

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
| `--all-programs` | 3 | 24 | 60 | 9,216 |

Remove `--plans-only` to skip generating the preview. Add `--reduced` for
one quarter of the annual evaluations. Use `--cases susceptible` to prepare
an individual case. Ledger reconciliation requires all four cases. Each
schedule uses four replicated budget studies and 16 enrollment studies
split by inventory and independent block. The native design evaluates each
schedule independently. The two ledgers share the resulting records.

- `inputs/plans/accounting.csv` previews the actual selections and payments.
  With either nutrient option, `price_screen.csv.gz` checks all 793 whole-cent
  prices against unrestricted offers. These analytical expectations are
  separate from the simulated schedules. The historical pooled payment
  retains the unrounded ratio of $264,227 to 8,260.8 acres.
- `report/fixed_treatment.csv` reprices each county plan once and retains
  overruns. `report/reenrollment.csv` records fresh cap-constrained plans.
  Matched programs have an acreage limit. Farm costs remain unknown.
- `report/primary_tp.csv` gives avoided phosphorus for 590 minus 329 in
  kg/year. Compare with the budget replication report for 329 minus 590
  in change at outlet 1. Signs align because avoided mass negates change.
  `cost_effectiveness.csv` divides mean spending by mean signed avoided mass.
  Adverse draws remain in the mean. Nonpositive or negligible means have
  no ratio. Two blocks supply only one degree of freedom for error estimates.
- Add `--holdout costs.csv` to the first ledger command to score independent
  observations. Without those records validation remains pending. Use
  `--plan TP 10` on a verified experiment to project the number of fresh
  blocks for an illustrative 10 kg/year target Monte Carlo standard error.

For a completed county-standard budget study, the following command
reprices the retained fields under all six funding schedules. It preserves
their original order, spending and inventory hashes, records overruns and
performs no selection or annual evaluation.

```bash
python -m examples.east_fork.tools.prices outputs/repriced --fixed-study outputs/fivemile_budget
```

### Historical prices

Retain historical files separately from freshly generated experiments.
Use the three original Cost 06 ZIPs for the first command. The next
two accept an extracted 24-program review or its checked tables.

```bash
python -m examples.east_fork.tools.archive cost outputs/check --archives archives
python -m examples.east_fork.tools.archive cost-summary archives/tables outputs/costs
python -m examples.east_fork.tools.archive cost-precision archives/tables outputs/precision
```

Use `archive cost-check DIRECTORY --kind funding` for a saved comparison.
Other choices are `cohort` for a complete BMPStrategy decision review,
`precision` for a precision summary and `report` for a payer-specific report.
Retain original figures for archived report verification. Fresh analyses
publish tables and manifests.

## Additional spatial and cost analyses

Use fresh output directories. The land command rebuilds six GIS layers and area tables from the bundled evidence. Add `--review review.gpkg` for independent priority and management polygons. Missing management evidence leaves available land unknown. Open the GeoPackage in a GIS to inspect the footprint.

```bash
python -m examples.east_fork.tools.land outputs/east_fork_landscape
python -m examples.east_fork.tools.field_costs outputs/services --draws 8192
python -m examples.east_fork.tools.field_costs outputs/services --verify
```

The field comparison uses the packaged generator for six uniform plans by default. Use `--from-review outputs/fivemile_prices` for completed native prices or give a verified historical review. Annual farm subtotals in 2026 dollars stay separate from FY 2025 enrollment. Use `--jobs` for observed contractor groupings and `--farm` for known local costs.

For capital decisions, supply completed single-site study directories. If both studies exist, start at the third command. No additional annual evaluations are needed for the seven design alternatives or 12 wetland candidates.

```bash
basin-bmp-run examples/east_fork/science/waterway/study_full.yaml outputs/waterway
basin-bmp-run examples/east_fork/science/wetland/fivemile/study_full.yaml outputs/wetland
python -m examples.east_fork.tools.structures outputs/structures --waterway outputs/waterway --wetland outputs/wetland
python -m examples.east_fork.tools.structures outputs/structures --verify
```

The channel top width and length and the wetland treatment pool determine billable area. Unknown pool areas, engineering expenses and farm margins remain unpriced. Supply `--pools` for measured candidate pools or `--pool-fraction` for an explicit sensitivity. Use `--capital` with a completed copy of the 2025 template for life-cycle costs.
