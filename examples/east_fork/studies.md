# Run the published East Fork studies

The [study list](studies.csv) gives a repository-relative input and fresh output
directory, expected annual evaluation count and retention level for every
published configuration. Run from the repository root after installation.
Use scope `factorial` for the [eight EF-08 studies](science/factorial/readme.md)
with 768 annual evaluations across the three practices.
Use scope `attainment` for the three [EF-10 studies](science/attainment/readme.md)
with 1,920 annual evaluations and eight fresh independent blocks.
The nine short science controls cover 69 evaluations on selected plans.
The four original watershed studies cover 3,021, including 3,000 in the
statistical stochastic study. The [36-evaluation preview](readme.md#run-a-smaller-stochastic-preview)
uses a separate copy. Keep those three designs separate.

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

For all studies, or a selection by scope, run the following in PowerShell.
Replace the first line with a filtered selection to run a subset.

```powershell
$studies = Import-Csv examples/east_fork/studies.csv
foreach ($row in $studies) {
    basin-bmp-run $row.study $row.output
    if ($LASTEXITCODE) { throw "Failed study $($row.study)" }
    basin-bmp-report $row.output
    if ($LASTEXITCODE) { throw "Failed report $($row.output)" }
}
```

In Bash, the published list has plain comma-free fields.

```bash
set -e
tail -n +2 examples/east_fork/studies.csv | while IFS=, read -r study output rest
do
    basin-bmp-run "$study" "$output"
    basin-bmp-report "$output"
done
```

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
in the list use LF line endings. Keep earlier review archives with their own
input and output manifests. Never substitute a fresh report for saved evidence.
