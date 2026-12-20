# Optional East Fork research

The [three BMP comparisons](../studies.md#three-bmp-comparisons) use
three rows of this catalog. They can be run independently of the
[four introductory runs](../studies.md#four-short-runs).
The [research catalog](studies.csv) lists 76 studies in total. Choose
a question below and run only the relevant rows. Each row gives a
repository-relative study, a suggested fresh output path and an evaluation count.

| Question | Catalog scope | Studies |
|---|---|---:|
| Which [watershed uncertainties](../watershed/uncertainty.md) affect the decision? EF-4 also uses the existing statistical balance control. | `watershed_uncertainty` | 5 |
| How do [input assumptions and model formulations](../docs/watershed_reference.md) affect the watershed comparison? | `original` | 4 |
| How do [sources](../science/sources/readme.md), [mass balance](../delivery.md), [delivery](../science/transport/readme.md) and [matched plans](../science/matched/readme.md) affect estimates? | `sources`, `balance`, `transport`, `matched` | 14 |
| Does [targeting or enrollment](../equal_budget/enrollment.md) change the practice comparison? | `enrollment` | 3 |
| How do [mixed programs and targeting](../fivemile/decisions.md) perform across draws? | `fivemile_programs`, `fivemile_targeting` | 2 |
| How do [local and total benefits](../monitoring/readme.md) compare near Fivemile monitoring sites? | `monitoring` | 1 |
| What changes with [treatment, manure recovery, geographic targeting and coverage](../livestock/treatment.md)? | `afo_treatment`, `afo_recovery`, `afo_targeting`, `afo_coverage` | 4 |
| How does [omitting a livestock source](../livestock/inventory.md) affect apparent benefits and remaining loads? | `afo_inventory` | 1 |
| Which [assumptions](../science/controls/readme.md) matter for [paired decisions](../science/readme.md)? | `controls`, `decisions` | 13 |
| How do loads, pathways and susceptibility interact on identical land? [EF-08](../fivemile/factorial/readme.md) | `factorial` | 8 |
| How often does one plan meet both nutrient targets? [EF-10](../fivemile/attainment/readme.md) | `attainment` | 3 |
| How much load reaches [treatment sites](../science/load_contact/readme.md), [waterways](../science/waterway/readme.md) and [wetlands](../science/wetland/readme.md)? | `load_contact`, `waterway`, `wetland` | 18 |

The five watershed uncertainty runs total 100 evaluations. EF-4 also
uses the statistical balance control, which appears once under `balance`.
The [four introductory runs](../studies.csv) and [nine empirical cases](../empirical/cases.csv)
have separate catalogs. They use the same framework commands.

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
$studies = Import-Csv examples/east_fork/research/studies.csv | Where-Object { $_.scope -eq "controls" }
foreach ($row in $studies) {
    basin-bmp-run $row.study $row.output
    if ($LASTEXITCODE) { throw "Failed study $($row.study)" }
    basin-bmp-report $row.output
    if ($LASTEXITCODE) { throw "Failed report $($row.output)" }
}
```

```bash
set -e
while IFS=, read -r study output scope rest; do
    if [ "$scope" = controls ]; then
        basin-bmp-run "$study" "$output"
        basin-bmp-report "$output"
    fi
done < examples/east_fork/research/studies.csv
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
digests against the three catalogs.
