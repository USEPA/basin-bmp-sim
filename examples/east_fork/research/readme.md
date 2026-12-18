# Optional East Fork research

The [three BMP comparisons](../studies.md#three-bmp-comparisons) use
three rows of this catalog. They can be run independently of the
[four introductory runs](../studies.md#four-short-runs).
The [research catalog](studies.csv) lists 77 studies in total. Choose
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
| What changes with [facility treatment, manure recovery and treatment coverage](../livestock/treatment.md)? | `afo_treatment`, `afo_recovery`, `afo_coverage` | 3 |
| How does [omitting a livestock source](../livestock/inventory.md) affect apparent benefits and remaining loads? | `afo_inventory` | 3 |
| Which [assumptions](../science/controls/readme.md) matter for [paired decisions](../science/readme.md)? | `controls`, `decisions` | 13 |
| How do loads, pathways and susceptibility interact on identical land? [EF-08](../fivemile/factorial/readme.md) | `factorial` | 8 |
| How often does one plan meet both nutrient targets? [EF-10](../fivemile/attainment/readme.md) | `attainment` | 3 |
| How much load reaches [treatment sites](../science/load_contact/readme.md), [waterways](../science/waterway/readme.md) and [wetlands](../science/wetland/readme.md)? | `load_contact`, `waterway`, `wetland` | 18 |

The five new watershed runs total 100 evaluations. The existing balance
control supplies EF-4's statistical reference. Count it once.

All 65 original studies remain available. Two untreated statistical source
studies now form the [livestock pair](../livestock/readme.md) in the
default list. The watershed and Fivemile introductions are smaller designs
that reuse the original inputs. EF-08 and EF-10 are under `fivemile/`.
The four original animal-source controls and six optional BMP studies
are under `livestock/`. The managed crop study remains in `science/sources/`.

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

## Previous experiments and verification

The [earlier demonstration](demonstration/readme.md) and [optional workflows](workflows.md)
cover pilot preparation, price sensitivity and comparisons across saved studies.
The [reproduction guide](reproduction.md), [watershed checks](verification.md)
and [Monte Carlo notes](monte_carlo.md) describe independent checks and sampling error.

The [landscape and field review](../landscape/readme.md) measures coverage in each
subwatershed and checks how much Fivemile land could support additional cover
crops. It runs offline without changing any of the four studies.

The [annual source comparison](../sources/readme.md) traces TN, TP and TSS to
modeled land, separates the illustrative livestock operations and tests
managed surface losses on the Fivemile corn and soybean footprint.

The [transport comparison](../transport/readme.md) evaluates additional
cover crops, no-till and nutrient management on the same ten hosts.
It follows the reductions through alternative pathways and checks likely
tile area, sediment delivery and the Harsha Lake boundary. In an additive
comparison, any outside load delivered unchanged in both scenarios cancels
from the absolute benefit. Whole-watershed percentages need a matching
baseline for the entire watershed.

The [practice and cost comparison](../practices/readme.md) builds a separate
runnable study using only the cultivated parts of those ten hosts. Compare
how the assumed response changes practice rankings and how much land a
fixed public budget covers. [Field evidence](../practices/field_evidence.md)
and [Ohio prices](../practices/costs.md) describe the conditions for each
transfer. The four original controls below keep their existing inputs.

The [Fivemile pilot](pilot/readme.md) compares **identical enrolled land**
with **equal public budgets**. The studies retain all inventories,
paired loads and framework variance components. The mapped drainage screen
influences enrollment only. The [sensitivity studies](pilot/readme.md#can-pathway-shares-reverse-a-ranking)
vary nutrient pathways, [spatial sharing](pilot/neighborhoods.md) and
[the relationship between loading and bypass](pilot/load_contact.md) separately.
See the [pilot preparation and replay instructions](workflows.md#prepare-and-audit-the-fivemile-pilot).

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

Reference revision [b04a638](https://github.com/GreyREvenson/basin-bmp-sim/tree/b04a638ff40e524a6b05913c59e3dd895d5bbfa5)
preserves the earlier commands and rendering code. Study and evaluation digests
in both lists use LF line endings. Keep earlier review archives with their own
input and output manifests. Never substitute a fresh report for saved evidence.
