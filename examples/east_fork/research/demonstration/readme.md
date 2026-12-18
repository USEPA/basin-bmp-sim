# What changes the choice of practice in East Fork?

The Fivemile Creek example compares additional no-till, cover crops and
nutrient management. Compare practices on identical land, then ask what
each could achieve under a common public spending limit. The main results
describe changes at the modeled crop source. Positive kg/yr means less
export. See the [31 scientific decisions](../../demonstration/evidence.md) for supporting
evidence and limitations.

## Run a published study

Start with the [nine equal-budget programs](../../equal_budget/readme.md).
After installing the project, use the repository root and a fresh destination.

```bash
basin-bmp-run examples/east_fork/equal_budget/study.yaml outputs/fivemile_budget
basin-bmp-report outputs/fivemile_budget
```

See the [introductory studies](../../studies.md) and [research catalog](../readme.md).
For the full pilot, follow the [preparation and analysis guide](../workflows.md).
Each study uses the installed annual model. The pilot defaults to FY 2025
Brown and Clermont standard payments (`county_standard`) and nutrient
scenario 370. Use `--payment-schedule statewide_standard` during pilot
preparation to apply historical rates to new enrollment. The four original
[East Fork studies](../../readme.md) use separate analysis budgets and
FY 2025 gross field prices.

### Would the preferred practice change?

The [paired decision comparison](decisions.md) varies pathway fractions,
spatial sharing and shallow TP susceptibility while holding each physical
plan fixed. Use at least two independent blocks to estimate Monte Carlo
error. For attainment, affordability and cost per kg, see the
[funding comparison](../../science/economics.md), the [24-program cost
comparison](programs.md) and [cost-effectiveness calculations](cost_report.md).

### Follow a wetland through a connected network

The [wetland experiment](wetland.md) checks four hectares by hand, then
traces seven whole Fivemile parcels. Compare six contact cases at three
nested reporting points.

## Verify a historical offline demonstration

The retired combined launcher produced an interactive `index.html`,
vector figures and PDF files. Keep an existing review intact, including
its original `decisions/`, `pilot/` and `wetland/` folders. To check it,
point the following command at the saved directory.

```bash
python -m examples.east_fork.tools.verify outputs/east_fork_demo --archived-demo
```

The original review recorded 55 reference files, 15 supplementary
inputs, result digests, script fingerprints, package versions and
experiment dimensions. Verification compares installed inputs and
recorded outputs. It cannot authenticate a replaced manifest or validate
local model assumptions. Compare scientific values across fresh runs,
since GeoPackage timestamps can change bytes. You can [reanalyze saved
decisions](decisions.md#reuse-saved-evaluations) or [verify the original
cost results](archive_check.md) without new simulations.

## What the studies compare

The [pilot](../pilot/readme.md) prepares 309 crop units on 3,635.75 ha
in Fivemile Creek. Its study files point to saved inventories for
the packaged statistical annual model. The pilot uses
unit delivery and omits animal sources. The framework's `BMPStrategy`
selects whole eligible fields, books each payment and enforces spending
or placement limits. The pilot derives each matched placement limit from
an unrestricted framework order and prepares prior-use eligibility.
The resulting `inventory_source` keeps enrollment fixed across cases.

| Main study | Plans per strategy | Maps | Response settings per map | Replicates | Evaluations over 24 strategies |
|---|---:|---:|---:|---:|---:|
| `fixed` uses uniform rates and nominal effects | 8 | 1 | 1 | 1 | 192 |
| `loads` changes field rates only | 8 | 4 | 1 | 1 | 768 |
| `stochastic` adds variable effects and failures | 8 | 4 | 2 | 2 | 3,072 |

Each possible map fixes the rate for every field and pollutant. A field
with a high export rate keeps that rate across all plans, response settings
and replicates on that map. This lets us ask how much placement matters
when the same high-loss fields persist. In the collected pilot directory,
`crossed_variance.csv` gives the contributions of maps, plans, response
settings and their interactions. The 4,032 reference evaluations share many inputs and have
limited [statistical precision](../pilot/precision.md).

Five additional studies hold performance at its nominal value with no failures.
They use the same saved plans, four seeds and one response per map.
Each adds 768 evaluations, bringing the program total to **7,872**.

| Compare with | Study | Change |
|---|---|---|
| `fixed` | `paths_uniform` | Vary TN and TP pathways widely at uniform rates. |
| `loads` | `paths_narrow`, `paths_wide` | Vary pathway fractions while retaining each field's original mass. |
| `loads` | `neighborhood`, `regional` | Partially share rates in 1 km cells or share one rate across the region. |

Use `summary.csv` and `paired.csv` to compare the eight studies.
See the [nitrogen ranking test](../pilot/readme.md#can-pathway-shares-reverse-a-ranking)
for a pathway interpretation. These sensitivity cases have no probability weights.

Two [exposure experiments](../pilot/readme.md#how-much-mass-can-a-practice-affect)
run separately. The first asks how much shallow phosphorus could respond
to changed fertilizer timing on the same nutrient management plans. The
second tests what happens when some or all surface sediment misses a
hypothetical grassed waterway. A third [load and contact experiment](../pilot/load_contact.md)
holds the set of contact fractions constant and varies which of 12 sites
receive the most contact. These three experiments add 64, 20 and 12
evaluations respectively. Another 160 evaluations replay one strategy
with detailed diagnostics for the five new cases. The complete pilot totals
8,096 annual evaluations, including the 64 susceptibility evaluations
and the 160 replays. The two separate waterway experiments add 32,
recovering the historical total of 8,128. Replays supply no additional
scientific draws. The workload and disk usage grow with plans and maps.

Use `--inventories` for the number of plans per strategy and `--landscapes`
for the number of possible maps. In the stochastic study, `--parameters`
sets the number of response settings crossed with **each** map and
`--replicates` controls repeated placement outcomes. `--seed` sets the
experiment seed. A one-cell check exercises the workflow without estimating
variability.

```bash
python -m examples.east_fork.tools.cases pilot outputs/east_fork_check --inventories 1 --landscapes 1 --parameters 1 --replicates 1
```

Run the studies listed in `outputs/east_fork_check/studies.csv` and
collect the resulting tables as described in the [workflow guide](../workflows.md). Each main
strategy uses a saved inventory source. The model evaluates TN, TP and TSS
together and pairs each plan with a baseline under the same conditions.

## Reading the results

- **Matched land.** Each practice treats the same units up to the
  `--area-limit-acres` setting (default 1,400).
  Compare practice responses under the same enrollment rule.
- **Public funding.** The independent `--public-budget-usd` setting
  (default $87,990) applies separately to each practice. Consider
  acreage and payments alongside avoided mass.
- **Prior use.** Use county proxies to restrict eligibility for no-till
  and cover crops before selection. A fresh draw from the eligible pool
  can change the order of fields. No comparable proxy is available for 590.
- **Enrollment.** Compare equal initial chances with area or drainage
  weighting. The tile screen influences enrollment only. Do not interpret
  the outcome as evidence of treatment contact.

## Separate whole-host model comparison

The [four-stage comparison](../../science/transport/readme.md)
uses the same ten whole parcels (200.92 ha) with suitable annual inputs.
These hosts have a different footprint from the Fivemile crop fragments.
Start with statistical sources and responses, remove subsurface credit,
substitute the PLET surface coefficients, then switch to native PLET/RUSLE
sources. This sequence separates changes in pathway credit, response and
source generation. The incremental magnitudes depend on the chosen order.
For the 36 results, pathway masses and rankings, use
`read_model_comparison` in the [delivery tools](../../tools/delivery.py)
on the four study directories named by case. Historical demonstrations
saved this table as `models.csv`.
Review the [sediment delivery assumptions](../../transport/readme.md)
before interpreting erosion estimates.

This internal comparison cannot establish agreement with an external
PLET implementation, validate local field loads or predict river
concentrations. Compare the [source assessment](../../sources/readme.md)
and [field evidence](../../practices/field_evidence.md) before applying
results to planning decisions.
