# How much of the phosphorus benefit depends on deep losses?

At the FY 2025 standard county payments and an $87,990 cap, the
[monitoring comparison](../monitoring/readme.md) gives nutrient management
(590) a 32.22 kg TP/yr advantage over no-till (329) across the crop area.
The sign depends on how much deep phosphorus those practices can affect.

## Specify the management action first

The [reference](../equal_budget/formulation.yaml) assigns an expected 30%
of annual total phosphorus (TP) to deep flow. It gives 329, 340 and 590
mean deep removal fractions of 0.02, 0.05 and 0.15. For 590, only the
**shallow** coefficient is conditional on a susceptible share averaging
one half. This is a long-term response scenario. The assumed efficiencies
have no verified local time horizon.

The [lower bound on deep treatment](formulation_deep_bound.yaml) assigns
zero susceptibility on the deep TP route, leaving the exported mass there.
It keeps all shallow, surface and other pollutant settings, including
the chance of adverse shallow response. Treat this as a short-horizon
sensitivity for a change in current management when old subsurface stores
remain isolated. Zero response is a limiting assumption. In particular,
the [evidence on new applications](../empirical/response/readme.md)
cannot identify all deep losses or the effect of multi-year soil P drawdown.
Confirm the actual 590 rate, timing and placement change, storage history,
particulate and dissolved fractions, pathways and observation period before
assigning local credit. Apply susceptibility only to coefficients conditional
on susceptible mass. Applying it again to a whole-field effect would reduce
the estimate twice.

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

The [eight paired rows](deep_blocks.csv) are the two arrays of
`replication_means`, indexed from one. Each block crosses two inventories,
two maps, two response profiles and two failure repeats per practice.
The first block shares its controls with the primary run. EF-10 uses
different seeds and four repeats per parameter set. Never join its blocks
to these by row number.

Within each block, pair records by practice, inventory, parameter set and
replicate. Verify equal inventory hashes within practice, evaluation seeds,
all baseline masses and unchanged TN and sediment results. Difference the
two gaps within each block. For each column, including the paired differences,
divide the sample standard deviation by √8. Every block shifts toward 329
when removing deep credit, but both programs win in some blocks of each
case. The shift is clearer than the preferred program. Extra independent
blocks can improve numerical precision. They cannot identify the true
deep response.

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
derives each term. Removing deep TP credit subtracts 0.045 from the 590
coefficient and 0.006 from 329. On the first two orders A329 averages
1,944.69 ha and A590 averages 1,396.52 ha. The reference gap crosses zero
at s ≈ 0.244. At s = 0.50 it changes from +41.27 to −17.77 kg TP/yr.
Across all eight block-specific areas, the corresponding expected gaps
average +42.85 and −16.57 kg TP/yr. These are expectations over new
scientific draws conditional on the same areas. They provide an independent check on the direction of the
sensitivity. Observed block means also reflect the particular shared draws.

For a narrower intervention, change only the timing of new fertilizer
applications in 590. Holding 329's reference response fixed, the case
with zero deep 590 credit alone gives −31.23 kg TP/yr on the first two
orders. Reproduce the condition by keeping only the 590 deep rule
alongside its existing shallow rule in a copy of the bound. This
analytical screen holds shallow susceptibility fixed at its assumed mean.
A local timing scenario would need a defensible shallow share too.
