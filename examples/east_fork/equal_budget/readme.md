# How far does $87,990 go in Fivemile Creek?

Compare no-till (329), cover crops (340) and nutrient management (590)
under three field selection rules. Each of the nine alternatives gets
its own public spending limit. The framework selects fields, prices
placements, stops at the budget and evaluates the resulting inventory
with the packaged statistical annual model.

For identical land or eligibility after prior adoption, use the
[matched-area and prior-use studies](enrollment.md). Their two inventory
IDs align with the two generated here. Use a fresh output folder after
updating the input GeoPackage.

## Reuse the same plans

For an existing [susceptibility study](../science/decisions/study_susceptible.yaml),
use its first block. The nine arms have the same field orders and scientific
settings. The [primary comparison](../monitoring/readme.md) already includes
the three uniform arms at `all_crops`. Read the two nutrient thresholds there.
Here `all_targets` also requires 40,000 kg/yr less sediment. Run the
standalone version below to test portability or when these results are absent.

## Run the example

After installing the project, run these commands from the repository
root. Use a fresh output directory.

```bash
basin-bmp-run examples/east_fork/equal_budget/study.yaml outputs/fivemile_budget
basin-bmp-report outputs/fivemile_budget
```

The folder contains every input required for the run. You can copy it
elsewhere and give the first command the new path to `study.yaml`.
No preliminary script or saved inventory is required.

## Follow one program

Open [study.yaml](study.yaml) and find `uniform_budget_329`. The shared
strategy settings specify two inventories, a cap of $87,990 each and up
to 309 whole-field placements. Each alternative allows only its own
practice. The YAML anchors share one parcel source per rule. The
[generator](../../../docs/standalone_generation.md#selection-designs-and-stopping)
selects one remaining eligible field at a time.

| Selection rule | Weight for one remaining field |
|---|---|
| Uniform | One |
| Area | Its share of the original cropped hectares |
| Drainage | Half its share of cropped hectares plus half its share of mapped tile-overlap hectares |

The generator renormalizes weights over the remaining fields. The same
physical seed and deterministic full-field designs give all three practices
the same draw order within a rule and inventory ID. Their payments determine
how many fields fit. The first unaffordable field ends enrollment, even if a
smaller field later in the order could fit. The cap lives in
`strategy_defaults.budget_usd`. An analysis budget only tests affordability
of existing plans.

[payments.csv](payments.csv) uses the FY 2025 Brown and Clermont county
standard rates from [cost_inputs.csv](../practices/cost_inputs.csv).
The rates are $18.15/ac for 329, $65.91/ac for 340 and $25.22/ac for
synthetic-only 590 (scenario 370). The framework converts the rates to
USD/ha and rounds each field payment to cents. These amounts measure public
payments. [Gross design costs](../practices/costs.md) answer a separate
question.

## Check the results

1. In `report/decision_report.json`, find the strategy name under
   `strategies`. Inspect `evaluated_implementation` for counts, actual
   spending and stopping reasons. The nine programs are alternatives,
   so adding their spending would count the same budget more than once.
2. Under `metrics`, read `TP_export` → `1` → `change` → `mean`.
   Change equals scenario minus baseline. A value of −100 means
   100 kg less total phosphorus exported per year. The same convention
   applies to total nitrogen (TN) and suspended solids (TSS).
3. Use `report/figures/plot_index.json` to find the phosphorus distributions
   and variance plots. The JSON report retains all three pollutants.
   Detailed records and ordered inventories remain in each strategy's
   `runs/<name>/stream.sqlite` for [replay](../../../docs/study_execution.md#reuse-identical-inventories).

[The evaluation](evaluation.yaml) crosses two inventories with two field
load maps and two shared response profiles per map. Two conditional
replicates give 16 evaluations per program and 144 in total. The maps,
profiles and inventories are reused. This small run checks the workflow
and cannot resolve a close ranking. The thresholds are illustrative.

## Inputs and interpretation

- [The land screen](../fivemile/pilot/land.md) supplies 309 crop units covering
  3,635.75 ha in HUC12 050902021102. The mapped tile overlap is 399.44 ha.
  Drainage weights guide offers. They do not set pollutant loading rates.
  Tile overlap uses the 2017 AgTile-US layer by Valayamkunnath et al.
  (2020), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/),
  intersected with the repeated crop footprint and summed by parent.
- The GeoPackages preserve the pilot's domain, reporting point and
  neighborhood load inputs. In `parcels.gpkg`, the attribute tables
  `weight_area` and `weight_drainage` give one `pid,value` pair per
  field. The latter also contains the two source areas in hectares for
  checking the weights. All fields are assumed eligible.
- [The formulation](formulation.yaml) uses the
  [partial susceptibility case](../fivemile/costs/decisions.md#what-changes-across-the-four-cases)
  with spatially clustered load rates, uncertain nutrient pathways and
  [signed efficiencies](bmp_efficiency.csv). Only the shallow TP effect
  of 590 is conditional on a susceptible fraction with mean 0.5.
  The experiment measures modeled crop-source mass with unit delivery.
  It excludes livestock, reservoir routing and unmodeled land.
- Compare [all 24 programs](../fivemile/costs/programs.md) to assess
  how acreage limits and prior use change the fields selected for each practice.
