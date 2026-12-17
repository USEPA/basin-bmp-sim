# What changes the choice of practice in East Fork?

The Fivemile Creek example compares additional no-till, cover crops and
nutrient management. Compare practices on identical land, then ask what
each could achieve under a common public spending limit. The main results
describe changes at the modeled crop source. Positive kg/yr means less
export. See the [31 scientific decisions](evidence.md) for supporting
evidence and limitations.

For a direct run, start with the [nine equal-budget programs](../equal_budget/readme.md).
For target attainment, affordability and cost per kg, use the
[funding and decision comparison](../science/economics.md). The offline
demonstration below adds scientific sensitivities and whole-host controls.

## Run the offline demonstration

Install the project from the repository root with
`python -m pip install -e .`. Choose a fresh output directory.

```bash
python -m scripts.east_fork_demo outputs/east_fork_demo
python -m scripts.east_fork_demo outputs/east_fork_demo --verify
```

The pilot and decision review use FY 2025 Brown and Clermont standard
payments (`county_standard`) and nutrient scenario 370 by default. The
[pricing options](../pilot/readme.md#choose-prices-and-limits) apply
to both stages. Use `--payment-schedule statewide_standard` to apply
the historical rates to new enrollment. Use the [archive check](archive_check.md)
for the historical cost results and rankings.

Open `outputs/east_fork_demo/index.html`. The review embeds the vector
figures and comparison tables. Follow the links to the PDF, source
register, input YAML and results. External sources require internet
access. The four [East Fork studies](../readme.md) use separate
analysis budgets and FY 2025 gross field prices.
To reuse the completed decision review for a price sensitivity, see the
[24-program cost comparison](programs.md) and the
[cost-effectiveness report](cost_report.md).

The [runner](../../../scripts/east_fork_demo.py) checks 55 reference
files and 15 supplementary inputs before use. Its manifest records
input and result digests, script fingerprints, package versions and
experimental dimensions. Verification compares installed inputs and all
recorded output files. It cannot authenticate a replaced manifest or
validate local model assumptions. Use new directories for reruns and
compare scientific values, since GeoPackage timestamps can change bytes.

## Would the preferred practice change?

Open `decisions/index.html` for the [paired decision review](decisions.md).
It checks the effect of changing pathway fractions, spatial sharing and
shallow TP susceptibility while keeping each physical plan fixed. Use
`--decision-blocks 2` or more to estimate Monte Carlo error. The
standalone command runs a smaller, independently repeated comparison.
The last page separates the phosphorus gap from the change in that gap
under each added assumption. You can [reanalyze a saved decision
review](decisions.md#reuse-saved-evaluations) without new simulations.

```bash
python -m scripts.east_fork_decisions outputs/fivemile_choices
```

## Follow a wetland through a connected network

The [wetland experiment](wetland.md) first checks four hectares by hand,
then traces seven whole Fivemile parcels. Compare six contact cases at
three nested reporting points. Open `wetland/index.html` in the demo
or run it separately with the same landscape and seed options.

```bash
python -m scripts.east_fork_wetland outputs/east_fork_wetland
```

## What the studies compare

The [pilot](../pilot/readme.md) prepares 309 crop units on 3,635.75 ha
in Fivemile Creek. It passes saved inventories to the framework's study
engine and uses the packaged statistical annual model. The pilot uses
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
when the same high-loss fields persist. See `pilot/crossed_variance.csv`
for the contributions of maps, plans, response settings and their
interactions. The 4,032 reference evaluations share many inputs and have
limited [statistical precision](../pilot/precision.md).

Five additional studies hold performance at its nominal value with no failures.
They use the same saved plans, four seeds and one response per map.
Each adds 768 evaluations, bringing the program total to **7,872**.

| Compare with | Study | Change |
|---|---|---|
| `fixed` | `paths_uniform` | Vary TN and TP pathways widely at uniform rates. |
| `loads` | `paths_narrow`, `paths_wide` | Vary pathway fractions while retaining each field's original mass. |
| `loads` | `neighborhood`, `regional` | Partially share rates in 1 km cells or share one rate across the region. |

Use the scientific inputs selector to explore all eight studies. The last two
figures show a [nitrogen ranking test](../pilot/readme.md#can-pathway-shares-reverse-a-ranking),
a targeting comparison and a separate sediment experiment. These are
sensitivity cases with no probability weights.

Two [exposure experiments](../pilot/readme.md#how-much-mass-can-a-practice-affect)
run separately. The first asks how much shallow phosphorus could respond
to changed fertilizer timing on the same nutrient management plans. The
second tests what happens when some or all surface sediment misses a
hypothetical grassed waterway. A third [load and contact experiment](../pilot/load_contact.md)
holds the set of contact fractions constant and varies which of 12 sites
receive the most contact. These three experiments add 64, 20 and 12
evaluations respectively. Another 160 evaluations replay one strategy
with detailed diagnostics for the five new cases. The default pilot runs
8,128 evaluations in total. Replays supply no additional scientific draws.

Use `--study-workers 4` if resources permit four independent studies at
once. The default is one. This option changes scheduling only. Each study
uses the standard engine with one worker. The workload and disk usage
grow with the number of plans and maps.

Use `--inventories` for the number of plans per strategy and `--landscapes`
for the number of possible maps. In the stochastic study, `--parameters`
sets the number of response settings crossed with **each** map and
`--replicates` controls repeated placement outcomes. `--seed` sets the
experiment seed. A one-cell check exercises the workflow without estimating
variability.

```bash
python -m scripts.east_fork_demo outputs/east_fork_check --inventories 1 --landscapes 1 --parameters 1 --replicates 1
```

The [pilot guide](../pilot/readme.md) describes how to rerun the generated
studies in `pilot/inputs/` and inspect the exported tables. Each main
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

The [four-stage comparison](../../../scripts/east_fork_demo_models.py)
uses the same ten whole parcels (200.92 ha) with suitable annual inputs.
These hosts have a different footprint from the Fivemile crop fragments.
Start with statistical sources and responses, remove subsurface credit,
substitute the PLET surface coefficients, then switch to native PLET/RUSLE
sources. This sequence separates changes in pathway credit, response and
source generation. The incremental magnitudes depend on the chosen order.
Inspect `models.csv` for the 36 results, pathway masses and rankings.
Review the [sediment delivery assumptions](../transport/readme.md)
before interpreting erosion estimates.

This internal comparison cannot establish agreement with an external
PLET implementation, validate local field loads or predict river
concentrations. Compare the [source assessment](../sources/readme.md)
and [field evidence](../practices/field_evidence.md) before applying
results to planning decisions.
