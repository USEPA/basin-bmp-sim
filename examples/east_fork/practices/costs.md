# What does a conservation payment cover?

One acre of basic cover crop carries an **$83.80 implementation benchmark**
in Ohio’s FY 2025 practice scenarios. The standard payment in both Brown
and Clermont counties is **$65.91**. The **$17.89** difference is the
benchmark residual. Estimating a farm’s net expense requires its actual
costs, savings, yield changes and payments.

Use the public column to ask how far a program budget stretches. Use the
gross column to compare the resources required to implement a practice.
A payment shifts part of the expense from one party to another. Adding it
to gross cost would count the same dollars twice.

## D23 · Match each design to its payment

The [East Fork FY 2025 list](https://www.nrcs.usda.gov/sites/default/files/2024-12/fy25-eqip-nwqi.pdf#page=1)
(S06) includes all five practices for Gladys, Solomon and Five Mile. We
choose FY 2025 to match both that list and the scenarios cited in the
[field cost table](../statistical/deterministic/bmp_cost.csv).
Version 2 of the [input table](cost_inputs.csv) matches 11 Ohio designs to Environmental
Quality Incentives Program (EQIP) payments. The Fivemile crop programs
use the following four rows, with one nutrient scenario per run. Amounts
are USD per treated field acre. Pages refer to the [Ohio scenario book](https://www.nrcs.usda.gov/sites/default/files/2024-11/fy25-oh-scenarios.pdf)
(S45) and [Ohio EQIP schedule](https://www.nrcs.usda.gov/sites/default/files/2024-11/fy25-oh-eqip.pdf)
(S46) in the [source guide](../evidence/source_guide.csv).

| Practice | Scenario and S45 page | Gross | County standard | County HU | S46 Brown / Clermont pages | Historical statewide standard (S46) |
|---|---|---:|---:|---:|---|---:|
| No-till 329 | [1, p. 307](https://www.nrcs.usda.gov/sites/default/files/2024-11/fy25-oh-scenarios.pdf#page=307) | 23.07 | 18.15 | 21.78 | 597 / 1072 | [17.31, p. 27](https://www.nrcs.usda.gov/sites/default/files/2024-11/fy25-oh-eqip.pdf#page=27) |
| Cover crop 340 | [1, p. 331](https://www.nrcs.usda.gov/sites/default/files/2024-11/fy25-oh-scenarios.pdf#page=331) | 83.80 | 65.91 | 79.09 | 599 / 1074 | [62.85, p. 29](https://www.nrcs.usda.gov/sites/default/files/2024-11/fy25-oh-eqip.pdf#page=29) |
| Nutrient management 590 | [370, p. 854](https://www.nrcs.usda.gov/sites/default/files/2024-11/fy25-oh-scenarios.pdf#page=854) | 32.07 | 25.22 | 30.27 | 640 / 1115 | [24.05, p. 70](https://www.nrcs.usda.gov/sites/default/files/2024-11/fy25-oh-eqip.pdf#page=70) |
| Nutrient management 590 | [369, p. 853](https://www.nrcs.usda.gov/sites/default/files/2024-11/fy25-oh-scenarios.pdf#page=853) | 42.13 | 33.14 | 39.76 | 640 / 1115 | Unavailable in this comparison |

The other seven rows document four grassed waterway designs (412) per
installed acre and three constructed wetland designs (656) per pool acre.
The crop programs omit these rows. Their units differ from the upstream
area draining to an installation. Use the [structural cost comparison](structural_costs.md)
to price those seven designs on the modeled footprints and check which
additional project expenses are still unknown.

The scenario descriptions determine which operations the comparison can represent.

- **329** assumes conversion from full-width tillage. The price category
  also covers strip-till. A shared price cannot establish the same pollutant
  response. We exclude the extra herbicide option in [scenario 36, p. 310](https://www.nrcs.usda.gov/sites/default/files/2024-11/fy25-oh-scenarios.pdf#page=310).
  That option assigns cover termination to 340 when a cover is present.
- **340** assumes a drilled winter cover after a row crop with low residue,
  no fertilizer for the cover and herbicide termination before spring planting.
  This fits a basic rye example. Winter-killed mixes and fields already
  managed with high residues require a fresh comparison.
- **590** defaults to synthetic fertilizer only (370) and prices a system of
  site-specific nutrient decisions and records. Scenario 369 uses prices
  for synthetic fertilizer and manure. It changes only the price inputs.
  The model keeps the same loads and response assumptions for a given field.

Brown and Clermont list identical payments for these designs. The
[pilot](../research/pilot/readme.md#choose-prices-and-limits) assumes all treated
acres qualify at one selected rate. The historically underserved (HU)
schedule describes an [eligibility category](https://www.nrcs.usda.gov/getting-assistance/payment-schedules)
(S47). Use it as a separate scenario. Check the applicable county,
eligibility, contract terms, caps, administrative costs and actual
enrollment before projecting spending.
[Ohio NRCS](https://www.nrcs.usda.gov/state-offices/ohio/payment-schedule)
(S22) reviews rates annually. For historical replication use the transcribed
FY 2025 rows of `fy25-oh-eqip.pdf` even if the live selector has changed.

## Reference prices and service uncertainty

The statistical and PLET/RUSLE examples each use the same gross FY 2025
rates in their deterministic and stochastic field studies. For 329, 340
and 590 they book a single per-hectare rate for the entire design. The
three benchmarks describe scoped designs. The available evidence does
not supply a distribution of complete local packages. Total costs can
still vary with enrolled acreage and the selected practices.

Use the [2026 itemized calculation](field_costs.md) to test service
price uncertainty on selected fields. Keep those charges separate from
the complete benchmarks and from the public rates used for enrollment.

## Reprice the same treatment

The [calculation](../tools/rates.py) checks each
scenario total divided by its typical acreage against the published unit
price within half a cent. It uses the published unit rates, dividing each
by 0.40468564224 ha/ac once. Preserve full precision through multiplication
by treated hectares. Count each practice once on its treatment area, even
when reporting several pollutants. Repricing leaves the locations and
responses fixed. Replanning under a binding budget can also change
the selected fields. Compare `fixed_treatment.csv` with `reenrollment.csv`
in the [funding workflow](../research/workflows.md) to separate the two effects.

The historical ten-unit study uses `statewide_standard` and scenario 370.
Per-hectare values below are rounded independently.

| Nominal USD/ha | Legacy fixed | Legacy mean | FY 2025 gross | Statewide payment | Benchmark residual |
|---|---:|---:|---:|---:|---:|
| No-till | 33 | 64.275 | 57.01 | 42.77 | 14.23 |
| Cover crop | 95 | 163.300 | 207.07 | 155.31 | 51.77 |
| Nutrient management | 38 | 86.525 | 79.25 | 59.43 | 19.82 |

- `legacy_fixed` sums the [original components](legacy/deterministic.csv),
  each at its stochastic fifth percentile. `legacy_mean` integrates the
  [archived curves](legacy/stochastic.csv) and adds their expectations.
  Both support [historical comparisons](../research/verification.md).
  Their price year and payer split are unresolved, so payment and residual stay empty.
- `fy25_unassisted` sets the public payment to zero.
  `fy25_eqip` assigns the scheduled payment to the program.
- `fy25_cost_up` adds ten percent to every gross price while holding the
  payment fixed. This round increment tests a shared price shock across
  all fields. It carries no forecast or probability. Under statewide
  pricing the cover crop residual rises from $20.95 to $29.33/ac.

Use one implementation on one crop cycle. A cost per kg for a sustained
annual benefit assumes the same operation and expense recur each year.
For a multi-year contract, identify which costs recur, separate transition
and equipment expenses, and match the duration of payments, costs and
benefits before annualizing them.

Under statewide pricing the no-till benchmark residual is $5.76/ac.
Field passes and fertilizer savings require separate evidence.
[Ohio State’s 2024 survey, p. 3](https://farmoffice.osu.edu/sites/aglaw/files/site-library/farmmgtpdf/Ohio%20Farm%20Custom%20Rates%20Factsheet%202024%20FinalA.pdf#page=3)
(S23) reports a $19/ac median for custom tandem disking from 15 responses.
We deduct nothing. A 2024 custom charge cannot establish a farm’s avoidable
FY 2025 expense, whether that pass would have occurred, or how much the
scenario price already accounts for.
