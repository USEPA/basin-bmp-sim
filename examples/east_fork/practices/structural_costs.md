# What area should the project pay for?

The connected Fivemile wetland receives runoff from 45.85 ha. Its modeled
pool occupies 2.399 ha. Applying the light planting rate to the pool
gives **$69,453.51** in FY 2025 dollars. Charging the entire contributing
area would overstate the pool cost by a factor of about 19.

## Run the comparison

Choose a new folder for each run. From the repository root, run

```bash
python -m scripts.east_fork_structural_costs outputs/structures
python -m scripts.east_fork_structural_costs outputs/structures --verify
```

Open `design_costs.csv`. Four rows price the same single channel and
three price the same connected wetland. Read each row as an alternative
estimate. The model books scenario 2 for each practice by default.
`booked_usd` is the amount in the saved inventory. Each row applies its
own `gross_usd` and two possible EQIP payments to the identical footprint.
The standard and historically underserved (HU) amounts are alternatives.
Adding a payment to gross cost would double count a transfer.

The [Ohio scenarios](https://www.nrcs.usda.gov/sites/default/files/2024-11/fy25-oh-scenarios.pdf)
(S45) set the gross rates. The [Ohio EQIP schedule](https://www.nrcs.usda.gov/sites/default/files/2024-11/fy25-oh-eqip.pdf)
(S46) gives matching rates in Brown and Clermont counties for these designs.
See [cost_inputs.csv](cost_inputs.csv) for both payment tiers and page numbers.
All rates below are per installed waterway acre or per wetland pool acre.

| Practice | Scenario | Scope | Gross USD/ac | S45 page |
|---|---:|---|---:|---:|
| 412 | 2 | Without checks | 3,944.73 | 565 |
| 412 | 5 | With checks | 6,629.48 | 568 |
| 412 | 9 | Crop season, without checks | 4,833.56 | 572 |
| 412 | 10 | Crop season, with checks | 7,518.31 | 573 |
| 656 | 12 | Earthwork, natural cover | 6,630.35 | 1087 |
| 656 | 2 | Light planting | 11,715.99 | 1086 |
| 656 | 1 | Dense planting | 15,054.05 | 1085 |

These alternatives have no assigned probabilities. Choosing a design
requires site engineering. The comparison holds pollutant response fixed
and cannot estimate the effect of adding checks or changing vegetation.
Waste storage (313) remains excluded until a facility type, size and cost
basis are available.

## Change prices on the same installations

```bash
python -m scripts.east_fork_structural_costs outputs/alternate --waterway-scenario 5 --wetland-scenario 12
python -m scripts.east_fork_structural_costs outputs/earlier --legacy-costs
```

The [runner](../../../scripts/east_fork_structural_costs.py) uses the
packaged inventory generator and annual evaluator. Keep the same
`--seed` and `--landscapes` for paired comparisons (defaults 901 and 4).
The legacy option books the [earlier fixed components](legacy/deterministic.csv).
The seven comparison rows still use the FY 2025 schedule.

- **Waterway.** Multiply installed length by average top width for the
  35–55 ft width class. In the [single-site study](../pilot/readme.md#surface-sediment-and-a-grassed-waterway),
  length is 25% of the perimeter and width is 35 ft. The separate 25%
  sediment share affects exposure only. The [12-site study](../pilot/load_contact.md)
  holds all 12 channels fixed across three contact assignments.
- **Wetland.** Interpret the modeled wetland footprint as the treatment
  pool for this example. The [connected study](../demonstration/wetland.md)
  retains the seed-1 design draw and upstream routing. Its separate
  one-hectare benchmark supplies an arithmetic check.

Read `installation.csv` in each experiment for the actual billable
quantities. Each gross amount and each payment is rounded to cents per
installation. Count it once across maps, routes and pollutants. Keep the
four experiments separate. Each `inputs/pricing.json` records the selected
schedule. Verification checks the saved files and recalculates the cost
comparisons without running new evaluations.

## Check the 12 local wetland candidates

[Table 3 of Nietch et al. (2024)](https://pmc.ncbi.nlm.nih.gov/articles/PMC11235211/)
pairs total wetland system area with drainage area at each Upper East Fork
site. These are separate from the waterway sites. The [transcription](wetland_candidates.csv)
keeps each published pair together. The paper's system areas do not
establish individual treatment pool areas. The default `sites.csv` shows
the geometry and `candidate_costs.csv` leaves the dollar amounts blank.

For surveyed pools, copy the transcription, fill only known `pool_ha`
values and pass the copy with `--pools path/to/sites.csv`. A positive
area may be at most the system area. For a hypothetical common share
use `--pool-fraction 0.5` in a separate run. This example assumes half
of each system is pool and has no empirical weight. The calculation
reports catchment ratios and three pool prices per known site. It makes
no site-specific removal prediction.

## From a design price to an annual project cost

Copy [capital_2025.json](capital_2025.json) and supply it with
`--capital path/to/capital.json`. Use constant FY 2025 dollars, a common
positive horizon in years and a real discount rate as a decimal.
Each practice profile applies to one job across its price alternatives.
Use separate runs when ancillary costs differ by design.

- At year zero, add only costs outside the quoted scope. Count shared
  mobilization once. Check engineering, drainage, blankets, inlets and
  outlets for channels, and dikes, controls and sediment basins for pools.
- At year end, charge maintenance, land opportunity cost and any dated
  repairs or replacements. Enter repair years as keys, for example
  `{"5": 800}`. Credit remaining value at the end of the final year.
- Leave unknowns as `null`. Use zero for a confirmed zero or an amount
  already covered elsewhere, and `{}` for confirmed absence of repairs.
  Retain the basis for those decisions with the project records.

`known_installation_usd` sums priced construction items.
`installation_usd` requires all upfront amounts. With horizon *n* and
rate *r*, the annuity factor is the sum of (1 + *r*) raised to −*t*
over years 1 through *n*. At zero interest the factor equals *n*.
`design_annual_usd` divides the gross benchmark by that factor.
`present_cost_usd` adds discounted future net expenses to installation
cost. `equivalent_annual_usd` divides this present cost by the same factor.
The [calculation](../../../scripts/east_fork_capital.py) lists missing
inputs in `unpriced` and withholds incomplete project totals. The default
inputs support comparison of design prices only.
