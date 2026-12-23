# How much of the phosphorus benefit depends on deep losses?

With deep losses eligible for treatment, nutrient management (590)
averaged **27.68 kg more phosphorus avoided per year** than no-till
(329). Removing deep credit shifted that gap to **31.94 kg less**.
All eight blocks shifted toward no-till. Uncertainty still prevents
a clear ranking. The [monitoring comparison](../monitoring/readme.md)
uses the first block, FY 2025 county payments and an $87,990 cap.

## Specify the management action first

The [reference](../equal_budget/formulation.yaml) assigns 30% of total
phosphorus (TP) to deep flow on average. Deep removal averages 2% for
329, 5% for cover crops (340) and 15% for 590. Only shallow 590 acts on
a susceptible share averaging one half. This represents a hypothetical
long-term response.

The [short-horizon bound](formulation_deep_bound.yaml) leaves all deep TP
untreated, as might occur when older stores remain isolated. Surface,
shallow and other pollutant settings stay fixed, including possible shallow
increases. [Recent applications](../empirical/response/readme.md) cannot
establish how long older phosphorus takes to respond.

Before assigning local credit, verify the actual rate, timing and placement
change, soil storage history, phosphorus forms, pathways and time horizon.
Applying susceptibility to a whole-field response can count it twice.

## Run the paired check

From the repository root use fresh output directories. The
[reference](study_deep_reference.yaml) and [bound](study_deep_bound.yaml)
each take 256 annual evaluations. They retain the two practices needed
for this decision. Cover crops remain in the primary comparison.

```bash
basin-bmp-run examples/east_fork/fivemile/study_deep_reference.yaml outputs/east_fork/fivemile_deep_reference
basin-bmp-report outputs/east_fork/fivemile_deep_reference
basin-bmp-run examples/east_fork/fivemile/study_deep_bound.yaml outputs/east_fork/fivemile_deep_bound
basin-bmp-report outputs/east_fork/fivemile_deep_bound
```

Select `TP_export`, location `1`, quantity `change`, left
`uniform_budget_329` and right `uniform_budget_590` under `estimates` in
each `report/replication_summary.json`. Left minus right change equals TP
avoided by 590 minus TP avoided by 329. Positive favors 590.

| Gap in avoided annual crop export | First block | Eight-block mean | Monte Carlo standard error |
|---|---:|---:|---:|
| Reference, kg TP/yr | +32.22 | +27.68 | 53.71 |
| Zero deep credit, kg TP/yr | −20.68 | −31.94 | 49.11 |
| Bound minus reference, kg TP/yr | −52.90 | −59.62 | 7.86 |

The [eight rows](deep_blocks.csv) align the two `replication_means`
arrays. Each block crosses two inventories, two maps, two responses and
two failure repeats per practice. EF-10 uses different seeds and four
repeats. Keep those blocks separate.

Pair practices across cases by inventory, parameter set and repeat.
Verify inventory hashes, seeds, baselines and unchanged nitrogen and
sediment. Subtract the two gaps within each block. For each series divide
the sample standard deviation by √8. Both programs win some blocks in
each case. More blocks improve precision without resolving the physical
assumption.

Using the [illustrative MCSE goal](attainment/precision.csv) of 2.5 kg TP/yr,
the pilot standard deviation of the **shift** suggests 80 independent
blocks in a separate run, rounding up (SD / 2.5)². The corresponding
projections for the two program gaps are 3,693 and 3,087 blocks. With
eight blocks, these projections are uncertain. Resolve the management
assumption first. Use fresh paired seeds and check the achieved error if
a finer simulation is warranted.

## Check the arithmetic on the selected land

Conditional on the funded hectares A329 and A590 and independent scientific
draws, at unit delivery, the expected gap under the reference is

`1.3 × 0.8875 × [(0.165 + 0.10 × s) × A590 − 0.136 × A329]`.

Here s is mean shallow susceptibility. The [expectation check](pilot/precision.md)
derives each factor. Zero deep credit subtracts 0.045 from 590 and 0.006
from 329. The first two plans average 1,944.69 ha for 329 and 1,396.52 ha
for 590. The reference gap changes sign at s ≈ 0.244. At s = 0.50 the
expected gap falls from +41.27 to −17.77 kg TP/yr when deep credit is
removed. Across all eight blocks the corresponding expectations are
+42.85 and −16.57 kg TP/yr. These averages over fresh draws on fixed areas
differ from the sampled results above.

For a narrower intervention, change only the timing of new fertilizer
applications in 590. Holding 329's reference response fixed, the case
with zero deep 590 credit alone gives −31.23 kg TP/yr on the first two
orders. Reproduce the condition by keeping only the 590 deep rule
alongside its existing shallow rule in a copy of the bound. This
analytical screen holds shallow susceptibility fixed at its assumed mean.
A local timing scenario would need a defensible shallow share too.
