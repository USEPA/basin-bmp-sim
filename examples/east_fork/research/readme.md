# Selecting an East Fork analysis

Start with the [three comparisons](../studies.md#three-bmp-comparisons).
To answer a follow-up question, filter the [catalog](../studies.csv) by
`scope` and select the row matching your question. Its `study`, `output`
and `report_flags` columns supply the command arguments.

| Role | Studies | Annual evaluations | Use |
|---|---:|---:|---|
| `core` | 3 | 200 | Worked applications |
| `extension` | 24 | 3,652 | Select a sensitivity or a paired comparison |
| `qa` | 55 | 2,179 | Check mechanisms, signed effects and accounting |
| `reference` | 5 | 3,093 | Reproduce the four portable bundles and original whole-host EF-3 |

The 87 studies total 9,124 annual evaluations, including the eight
[empirical cases](../empirical/readme.md) under `suite=empirical`. Reused
plans and draws mean the count measures computational work.
[Generated studies](workflows.md) have separate lists.

| What could change the answer? | Catalog scopes |
|---|---|
| [Land, loads or participation](../watershed/uncertainty.md) | Compare `watershed_cultivated` with `watershed_uncertainty`. Add `balance` for the EF-4 sediment check. |
| [Source accounting](../science/sources/readme.md) or [delivery](../delivery.md) | `sources`, `balance`, [transport](../science/transport/readme.md) and [matched](../science/matched/readme.md) |
| [Eligibility](../equal_budget/enrollment.md) or [practice mix](../fivemile/decisions.md) | `enrollment`, `fivemile_programs`, `fivemile_targeting` |
| [Deep phosphorus treatment](../fivemile/deep.md) | Pair both `fivemile_deep` studies. Use `monitoring` for local versus total benefits. |
| [Livestock coverage](../livestock/inventory.md) | Compare `afo_recovery` with storage in `afo_treatment`. Use `afo_baseline` for full collection. Keep `pasture` separate. |
| [Field responses](../science/controls/readme.md) | `controls`, [decisions](../science/readme.md), [factorial](../fivemile/factorial/readme.md) |
| [Payments and nutrient thresholds](../fivemile/attainment/readme.md) | `attainment` |
| [Load reaching treatment](../science/load_contact/readme.md) | `load_contact`, [waterway](../science/waterway/readme.md), [wetland](../science/wetland/readme.md) |

## Reuse results without losing the comparison

Use `key` to identify a study, `alias` for earlier names and `boundary`
to check which totals are comparable. If `reuse_from` names another
study, look there for equivalent outcomes. Match input versions,
inventories, annual seeds and reporting locations before comparing rows.

| Earlier analysis | Read these records |
|---|---|
| EF-2 | Inventory 1, `mixed_300`, from `watershed_combined`. The [attainment command](monte_carlo.md) reads all eight outcomes. |
| Three unrestricted crop programs | `all_crops` from `monitoring`. Apply the separate TSS threshold to reproduce the three-target result. |
| Nine pure-practice budget arms | First block of `science_decisions_study_susceptible`. Keep the budget definition and original plan costs. |
| Three mixed targeting arms | Block 1 of `fivemile_targeting`. The five remaining arms are in `fivemile_decisions`. |
| L4, L6 and L7 | [L2 regional identities](../livestock/treatment.md) under the current disjoint routing. Recheck before reuse if regions share loads or capacity. |
| Cover crop response control | Uniform 340 and 590 arms at the reference price in `attainment_uniform`, paired with `block_weak`. See [paired checks](../empirical/response/paired_checks.md). |

## Run one comparison

```powershell
# One comparison, followed by its standard report
basin-bmp-run examples/east_fork/science/decisions/study_susceptible.yaml outputs/paired_tp
basin-bmp-report outputs/paired_tp
```

In `report/replication_estimates.csv`, filter on `TP_export`, outlet `1`,
quantity `change`, left `uniform_budget_329` and right `uniform_budget_590`.
The report subtracts the right change from the left. A positive result
means 590 avoided more phosphorus. Estimate precision across independent
blocks. Repeating the same seeds adds no information.

## Run a group

Run either loop from the repository root to execute nine controls
(69 evaluations). Replace `controls` with `factorial` for EF-08 (768)
or `attainment` for EF-10 (1,920). Use fresh output folders.

```powershell
$studies = Import-Csv examples/east_fork/studies.csv | Where-Object { $_.scope -eq "controls" }
foreach ($row in $studies) {
    basin-bmp-run $row.study $row.output
    if ($LASTEXITCODE) { throw "Failed study $($row.study)" }
    $flags = @()
    if ($row.report_flags) { $flags = @($row.report_flags) }
    basin-bmp-report @flags $row.output
    if ($LASTEXITCODE) { throw "Failed report $($row.output)" }
    if ($flags.Count -and !(Test-Path "$($row.output)/report/diagnostics/index.json")) {
        throw "Missing diagnostics for $($row.study)"
    }
}
```

```bash
set -e
while IFS=, read -r study output scope strategies blocks count retention sh eh flag rest; do
    if [ "$scope" = controls ]; then
        basin-bmp-run "$study" "$output"
        if [ "$flag" = --diagnostics ]; then
            basin-bmp-report --diagnostics "$output"
            test -f "$output/report/diagnostics/index.json"
        else
            basin-bmp-report "$output"
        fi
    fi
done < examples/east_fork/studies.csv
```

## Study design and verification

| Question | Guide |
|---|---|
| Which land is represented? | [Watershed coverage](../landscape/readme.md) and [Fivemile crop units and spatial groups](../fivemile/pilot/land.md) |
| How are loads and delivery compared? | [Annual sources](../sources/readme.md) and [transport on ten hosts](../transport/readme.md) |
| Which practices and prices apply? | [Cultivated area](../practices/readme.md), [field evidence](../practices/field_evidence.md) and [Ohio prices](../practices/costs.md) |
| What does the pilot hold fixed? | [Matched land and equal budgets](../fivemile/pilot/readme.md), [pathways](../fivemile/pilot/readme.md#can-pathway-shares-reverse-a-ranking) and [load bypass](../fivemile/pilot/load_contact.md) |
| How do I reproduce a comparison? | [Pilot replay](workflows.md#prepare-and-audit-the-fivemile-pilot), [payment schedules](../science/economics.md) and [other workflows](workflows.md) |
| How do I check a result? | [Reproduction](reproduction.md), [watershed checks](verification.md) and [Monte Carlo uncertainty](monte_carlo.md) |

## What to retain

Keep the study plan, runs, manifests and reports together. Choose
`detailed` before running if you need inventory replay, parcel overlap
or repricing. Match records by block, inventory, parameter set, replicate,
seeds, model case, price schedule, outlet and units.

An unchanged outside load cancels from the absolute difference if it adds
the same mass to both scenarios. A watershed percentage still requires
a whole-watershed baseline. The 309 Fivemile crop units overlap the
2,563 parcels covering 38.03% of East Fork.

Catalog checksums cover study, evaluation and model YAML with line endings
normalized to LF. A comment edit changes the file checksum even when the
settings stay identical. Use run manifests for resolved inputs and results.
