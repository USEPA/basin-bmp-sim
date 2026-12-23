# What if the largest sediment loads miss treatment?

Reassign the same contact fractions across 12 grassed waterways on
one fixed Fivemile load map. Average contact stays at 50% by site.
Yet **16.61% to 83.39% of the design sediment load** reaches treatment,
depending on whether high-load sites have high bypass.

| Study | Assignment of contact fractions | Mass-weighted contact | TSS avoided, kg/yr |
|---|---|---:|---:|
| [Independent](study_independent.yaml) | One shuffle independent of load | 44.11% | 907.50 |
| [High bypass](study_high_bypass.yaml) | Largest loads get least contact | 16.61% | 341.86 |
| [Low bypass](study_low_bypass.yaml) | Largest loads get most contact | 83.39% | 1,715.73 |

With constant positive efficiency, opposite rankings bound removal.
If all permutations are equally likely, each site averages 50% contact.
The expected reduction is 40% × 50% × 5,143.98 = **1,028.80 kg TSS/yr**,
midway between the bounds because opposite fractions sum to one.
See `permutation_mean_removed_kg_yr` in `load_contact.csv`. The first
row is one shuffle. Neither the shuffle nor the bounds estimate actual
drainage probabilities.

## Run a case

From the repository root, choose a fresh output directory.

```bash
basin-bmp-run examples/east_fork/science/load_contact/study_independent.yaml outputs/contact_independent
basin-bmp-report outputs/contact_independent --diagnostics
```

Use a new output folder per case. Preserve relative paths to the
[domain and outlets](../../equal_budget/readme.md) and
[waterway costs and efficiencies](../waterway/readme.md).

## Check the comparison or change the map

1. Run the independent case. Find the `bmp_exposure` CSV in
   `report/diagnostics/index.json`. Sum `diagnostic.exposed_kg_yr` and
   divide by summed `diagnostic.design_kg_yr` for mass-weighted contact.
   Summed removal equals the negative of the paired TSS export change.
2. Sort the 12 rows by increasing `diagnostic.design_kg_yr`, breaking
   ties by increasing numeric `diagnostic.source_pid`. Number them 0 to 11.
3. For row number *k*, assign contact *k*/11 in
   [low bypass](formulation_low_bypass.yaml) and (11 − *k*)/11 in
   [high bypass](formulation_high_bypass.yaml). Match each fraction to
   its source ID. Check that all three cases retain the same inventory and
   pretreatment design masses.

The supplied assignments use landscape seed `8931848996226405986`.
**Changing the map requires preparing the ranked inputs again.** Set
the same new landscape seed in all three evaluation files and repeat
steps 1–3 before running the ranked studies. The independent case can
keep its fixed shuffle or use a fresh permutation unrelated to the loads.

For several maps, use the [waterway workflow](../../research/workflows.md).
Complete the independent studies first. Then use the `ranked` preparation
step to derive separate assignments from the retained incoming masses
for each map. Run the studies in `ranked.csv` and collect the results.
Each order must use exactly the same set of fractions on its own map.

## What the model holds fixed

The sites occupy positions 149–160 of 309 crop units ranked by increasing
area and then parent ID. The statistical annual model draws surface total
suspended solids (TSS) rates from a curve with mean 250 kg/ha/yr. One
quarter of each unit's load enters its CPS 412 design, which removes 40%
of contacting sediment. The 12 installations together cost $61,711.86 at
the FY 2025 Ohio scenario 2 gross rate. The three studies represent
alternative assumptions about these same installations. Actual hydraulic
connectivity remains unknown.
