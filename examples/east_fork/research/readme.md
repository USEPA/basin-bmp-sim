# Selecting an East Fork analysis

The [catalog](../studies.csv) lists one row per directly runnable study.
Start with the [three comparisons](../studies.md#three-bmp-comparisons).
Filter by question before running any optional cases.

| Role | Studies | Annual evaluations | Use |
|---|---:|---:|---|
| `core` | 3 | 200 | Worked applications |
| `extension` | 24 | 3,652 | Select a sensitivity or a paired comparison |
| `qa` | 55 | 2,179 | Check mechanisms, signed effects and accounting |
| `reference` | 5 | 3,093 | Reproduce the four portable bundles and original whole-host EF-3 |

The 87 entries span 9,124 evaluations if each runs once. Some share plans
and draws. The count describes computational work, not sample size.
The eight [empirical cases](../empirical/readme.md) are included under
`suite=empirical`. The [optional workflows](workflows.md) generate their
own temporary lists and are outside these totals.

| Question | Select by scope or key |
|---|---|
| Which assumptions change a [watershed decision](../watershed/uncertainty.md)? | `watershed_cultivated` for the application. Use `watershed_uncertainty` for participation, whole hosts and delivery. EF-4 also uses `balance`. |
| Are [mass and delivery](../delivery.md) consistent? | `sources`, `balance`, `transport` and `matched` check [source accounting](../science/sources/readme.md), [formulations](../science/transport/readme.md) and [matched hosts](../science/matched/readme.md). |
| Can [eligibility](../equal_budget/enrollment.md) or [practice mix](../fivemile/decisions.md) change enrollment? | `enrollment`, `fivemile_programs` and `fivemile_targeting`. The two matched designs retain their inventory-specific field counts and masks. |
| Does a [nutrient response](../fivemile/deep.md) survive a different pathway assumption? | Both `fivemile_deep` rows on matching draws. Use `monitoring` to separate local and total avoided mass. |
| What if treatment does not reach all [livestock sources](../livestock/inventory.md)? | Use the regional partition of `afo_treatment`. Compare `afo_recovery` with storage alone. `afo_baseline` checks a boundary. `pasture` has a different source budget. |
| Which effects are consequences of the design? | `controls` and `decisions` for [mechanisms](../science/controls/readme.md) and [paired decisions](../science/readme.md). `factorial` for the eight [matched cases](../fivemile/factorial/readme.md). |
| How often are both nutrient thresholds met? | `attainment` for [payment and target sensitivity](../fivemile/attainment/readme.md). |
| How much load reaches treatment? | `load_contact` for [twelve sites](../science/load_contact/readme.md), `waterway` and `wetland` for [channel](../science/waterway/readme.md) and [wetland](../science/wetland/readme.md) controls. |

## Reuse results without losing the comparison

Use the unique `key` for joining published results, `alias` for older
names, and `boundary` to screen incompatible totals. A nonempty
`reuse_from` identifies another study containing the same outcomes for
the stated comparison. Retain the original study only for QA or a distinct
reporting requirement. Run each member of a paired contrast on the same
input version and compare the complete keys and annual seeds.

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

In `report/replication_estimates.csv`, select `TP_export`, outlet `1`,
quantity `change`, left `uniform_budget_329` and right `uniform_budget_590`.
The difference in changes equals the avoided phosphorus for 590 minus
that for 329. A positive result favors 590. Use the paired error across
independent blocks. Repeating the same seeds adds no precision.

## Run a group

For example, the nine short controls total 69 evaluations. Select another
scope in the same way. EF-08 totals 768 evaluations and EF-10 totals 1,920.
Use the linked study guides for block reports and interpretation.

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

In an additive comparison, an outside load delivered unchanged in both
scenarios cancels from the absolute benefit. Percentages for the entire
watershed require a matching whole-watershed baseline.

## What to retain

Keep the study plan and manifest, each strategy run and its manifest, and
the report directory together. Summary retention supports aggregate decisions.
For parcel overlap, inventory replay, individual outcomes or repricing, prepare
a separate detailed copy before execution. Keep original inventory IDs even
for a one-inventory slice. Preserve parameter set, replicate, block, all seeds,
model case, schedule, physical identity, units and outlet at every join.
Report annual export in kg/yr and payments in USD. Use scenario minus baseline
for change and its negative for avoided mass. Keep all signs. Fivemile's 309
crop units and the 2,563 parcels covering 38.03% of the watershed have different
source boundaries.

Preserve LF line endings in the study YAML files when checking their
digests against the catalog. The checks normalize CRLF to LF for text.
The three hashes cover the study, evaluation and model YAML respectively.
The study and run manifests identify the resolved input assets and results.
