# What does a conservation payment cover?

For one acre of basic cover crop in FY 2025, compare three amounts.

| Amount | What it measures |
|---|---|
| $83.80 gross | Ohio's benchmark cost to implement the design |
| $65.91 public | Standard payment against the program cap in Brown and Clermont counties |
| $17.89 residual | Gross benchmark less payment |

Adding the payment to gross cost double counts the transfer. To estimate
net farm expense, collect actual costs, savings, yield changes and payments.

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

| Practice | Scenario and S45 page | Gross | County standard | County HU | S46 Brown / Clermont pages | Statewide standard (S46) |
|---|---|---:|---:|---:|---|---:|
| No-till 329 | [1, p. 307](https://www.nrcs.usda.gov/sites/default/files/2024-11/fy25-oh-scenarios.pdf#page=307) | 23.07 | 18.15 | 21.78 | 597 / 1072 | [17.31, p. 27](https://www.nrcs.usda.gov/sites/default/files/2024-11/fy25-oh-eqip.pdf#page=27) |
| Cover crop 340 | [1, p. 331](https://www.nrcs.usda.gov/sites/default/files/2024-11/fy25-oh-scenarios.pdf#page=331) | 83.80 | 65.91 | 79.09 | 599 / 1074 | [62.85, p. 29](https://www.nrcs.usda.gov/sites/default/files/2024-11/fy25-oh-eqip.pdf#page=29) |
| Nutrient management 590 | [370, p. 854](https://www.nrcs.usda.gov/sites/default/files/2024-11/fy25-oh-scenarios.pdf#page=854) | 32.07 | 25.22 | 30.27 | 640 / 1115 | [24.05, p. 70](https://www.nrcs.usda.gov/sites/default/files/2024-11/fy25-oh-eqip.pdf#page=70) |
| Nutrient management 590 | [369, p. 853](https://www.nrcs.usda.gov/sites/default/files/2024-11/fy25-oh-scenarios.pdf#page=853) | 42.13 | 33.14 | 39.76 | 640 / 1115 | Unavailable in this comparison |

The [structural comparison](structural_costs.md) prices four grassed
waterways (412) by installed acre and three wetlands (656) by pool acre.
Upstream drainage acreage does not enter those prices.

Match crop rates to the field operation.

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
[pilot](../fivemile/pilot/readme.md#choose-prices-and-limits) assumes all treated
acres qualify at one selected rate. The historically underserved (HU)
schedule describes an [eligibility category](https://www.nrcs.usda.gov/getting-assistance/payment-schedules)
(S47). Use it as a separate scenario. Check the applicable county,
eligibility, contract terms, caps, administrative costs and actual
enrollment before projecting spending.
[Ohio NRCS](https://www.nrcs.usda.gov/state-offices/ohio/payment-schedule)
(S22) reviews rates annually. The input table fixes the FY 2025 rows
so that each run uses the same rates even when the online schedule changes.

## Reference prices and service uncertainty

Statistical and PLET/RUSLE field studies use the same FY 2025 gross
rates in fixed and stochastic runs. Each design has one per-hectare
rate. Total cost varies with practice mix and area. Local evidence
cannot establish the distribution of complete implementation costs.

The [2026 itemized calculation](field_costs.md) varies service charges
only. Keep it separate from gross benchmarks and enrollment payments.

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

The [ten-unit comparison](readme.md) defaults to `statewide_standard`
and scenario 370. Each per-hectare value below is rounded independently.

| Nominal USD/ha | FY 2025 gross | Statewide payment | Benchmark residual |
|---|---:|---:|---:|
| No-till | 57.01 | 42.77 | 14.23 |
| Cover crop | 207.07 | 155.31 | 51.77 |
| Nutrient management | 79.25 | 59.43 | 19.82 |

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
