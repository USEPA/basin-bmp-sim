# Who pays for a hectare of treatment?

One hectare of basic cover crop carries a **$207.07 implementation benchmark**
in Ohio’s FY 2025 practice scenarios. The corresponding statewide standard
payment is **$155.31**. The difference, **$51.77**, is the producer’s
remaining expense before any other costs, savings or revenue changes.
Rounding the three numbers separately explains the one-cent difference.

Use the public column to ask how far a program budget stretches. Use the
gross column to compare the resources required to implement a practice.
A payment shifts part of the expense from one party to another. Adding it
to gross cost would count the same dollars twice.

## D23 · Match each design to its payment

The [East Fork FY 2025 list](https://www.nrcs.usda.gov/sites/default/files/2024-12/fy25-eqip-nwqi.pdf#page=1)
(S06) includes all three practices for Gladys, Solomon and Five Mile. We
choose FY 2025 to match both that list and the scenarios cited in the
[existing cost components](../statistical/deterministic/bmp_cost.csv).
The [input table](cost_inputs.csv) records one Ohio state average design
and its corresponding standard Environmental Quality Incentives Program
(EQIP) payment per acre. See [S45 and S46](../evidence/source_guide.csv).
Page numbers refer to the historical PDFs.

| Practice | FY 2025 scenario and page in S45 | Gross USD/ac | Statewide page in S46 | EQIP USD/ac | Producer USD/ac |
|---|---|---:|---|---:|---:|
| No-till 329 | [1, p. 307](https://www.nrcs.usda.gov/sites/default/files/2024-11/fy25-oh-scenarios.pdf#page=307) | 23.07 | [27](https://www.nrcs.usda.gov/sites/default/files/2024-11/fy25-oh-eqip.pdf#page=27) | 17.31 | 5.76 |
| Cover crop 340 | [1, p. 331](https://www.nrcs.usda.gov/sites/default/files/2024-11/fy25-oh-scenarios.pdf#page=331) | 83.80 | [29](https://www.nrcs.usda.gov/sites/default/files/2024-11/fy25-oh-eqip.pdf#page=29) | 62.85 | 20.95 |
| Nutrient management 590 | [370, p. 854](https://www.nrcs.usda.gov/sites/default/files/2024-11/fy25-oh-scenarios.pdf#page=854) | 32.07 | [70](https://www.nrcs.usda.gov/sites/default/files/2024-11/fy25-oh-eqip.pdf#page=70) | 24.05 | 8.02 |

The scenario descriptions determine which operations the comparison can represent.

- **329** assumes conversion from full-width tillage. The price category
  also covers strip-till. A shared price cannot establish the same pollutant
  response. We exclude the extra herbicide option in [scenario 36, p. 310](https://www.nrcs.usda.gov/sites/default/files/2024-11/fy25-oh-scenarios.pdf#page=310).
  That option assigns cover termination to 340 when a cover is present.
- **340** assumes a drilled winter cover after a row crop with low residue,
  no fertilizer for the cover and herbicide termination before spring planting.
  This fits a basic rye example. Winter-killed mixes and fields already
  managed with high residues require a fresh comparison.
- **590** assumes synthetic fertilizer only and prices a system of site-specific
  nutrient decisions and records. A calculation isolating one rate or timing
  change cannot identify its separate cost. Manure has different scenarios.

The schedule is a common benchmark across fields. It assumes all treated
area qualifies and receives the listed rate. Actual contract terms, caps,
county rates, [enhanced payment categories](https://www.nrcs.usda.gov/getting-assistance/payment-schedules)
(S47), administrative costs and enrollment are outside this calculation.
[Ohio NRCS](https://www.nrcs.usda.gov/state-offices/ohio/payment-schedule)
(S22) reviews rates annually. For historical replication use the transcribed
FY 2025 rows of `fy25-oh-eqip.pdf` even if the live selector has changed.

## Reprice the same treatment

The [calculation](../../../scripts/east_fork_practice_costs.py) checks each
scenario total divided by its typical acreage against the published unit
price within half a cent. It uses the published unit rates, dividing each
by 0.40468564224 ha/ac once. Preserve full precision through multiplication
by treated hectares. Count each practice once on its treatment area, even
when reporting several pollutants. Repricing leaves the locations and
responses fixed. Replanning under a binding budget is a different experiment.

| Nominal USD/ha | Fixed control | Stochastic expectation | FY 2025 gross | EQIP payment | Residual |
|---|---:|---:|---:|---:|---:|
| No-till | 33 | 64.275 | 57.01 | 42.77 | 14.23 |
| Cover crop | 95 | 163.300 | 207.07 | 155.31 | 51.77 |
| Nutrient management | 38 | 86.525 | 79.25 | 59.43 | 19.82 |

- `control_fixed` sums the shipped fixed components, each at its stochastic
  fifth percentile. `control_mean` integrates the [piecewise linear quantile
  curves](../statistical/stochastic/bmp_cost.csv) and adds their expectations,
  matching the [paired inventories](../../../scripts/east_fork_matched.py).
  Their gross column holds the illustrative price only. The price year
  and payer split are unresolved, so the two payer fields stay empty.
- `fy25_unassisted` leaves the entire amount with the producer.
  `fy25_eqip` assigns the scheduled payment to the program.
- `fy25_cost_up` adds ten percent to every gross price while holding the
  payment fixed. This round increment tests a shared price shock across
  all fields. It carries no forecast or probability. The producer’s
  cover crop residual rises from $20.95 to $29.33/ac, a 40% increase.

Use one implementation on one crop cycle. A cost per kg for a sustained
annual benefit assumes the same operation and expense recur each year.
For a multi-year contract, identify which costs recur, separate transition
and equipment expenses, and match the duration of payments, costs and
benefits before annualizing them.

Actual net farm expense also depends on changes in yield, fertilizer use,
field passes and other costs absent from the benchmark. With all else
fixed, $5.76/ac of additional savings would offset the 329 producer
residual. [Ohio State’s 2024 survey, p. 3](https://farmoffice.osu.edu/sites/aglaw/files/site-library/farmmgtpdf/Ohio%20Farm%20Custom%20Rates%20Factsheet%202024%20FinalA.pdf#page=3)
(S23) reports a $19/ac median for custom tandem disking from 15 responses.
We deduct nothing. A 2024 custom charge cannot establish a farm’s avoidable
FY 2025 expense, whether that pass would have occurred, or how much the
scenario price already accounts for.
