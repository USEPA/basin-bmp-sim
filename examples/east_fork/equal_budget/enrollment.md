# Which fields can participate in Fivemile Creek?

These two studies add **nine matched-area programs** and **six programs
with prior use** to the [nine equal-budget alternatives](readme.md).
They use the same 309 crop units, FY 2025 county payments, scientific
inputs and packaged statistical annual model. All three studies generate
inventories through the framework. No saved offers or preliminary script
are required to run them.

## Run both inventory IDs

Run from the repository root after installation. Choose fresh output
directories. The parcel GeoPackage has four new eligibility tables,
so an earlier checkpoint refers to a different input file.

```bash
basin-bmp-run examples/east_fork/equal_budget/study_enrollment_1.yaml outputs/fivemile_enrollment_1
basin-bmp-report outputs/fivemile_enrollment_1
basin-bmp-run examples/east_fork/equal_budget/study_enrollment_2.yaml outputs/fivemile_enrollment_2
basin-bmp-report outputs/fivemile_enrollment_2
```

The [first study](study_enrollment_1.yaml) and [second study](study_enrollment_2.yaml)
each define 15 alternatives. Each study keeps `n_realizations: 2` and
selects its original ID through `experiment.inventory_ids`. This preserves
the physical seed and the evaluation keys shared with [study.yaml](study.yaml).
The two draws have different field counts and prior-use assumptions.
Combining both IDs under a single placement count would change the acreage test.

## Matched land

Within each targeting rule and inventory ID, compare no-till (329),
cover crops (340) and nutrient management (590) on identical fields.
The acreage ceiling is 1,400 acres (566.56 ha). The next whole field
cannot be split or skipped. The counts below come from the full native
orders for seed 12701.

| Targeting rule | ID 1 fields | ID 1 acres | ID 2 fields | ID 2 acres |
|---|---:|---:|---:|---:|
| Uniform | 46 | 1,329.49 | 41 | 1,335.75 |
| Crop area | 29 | 1,383.90 | 32 | 1,366.26 |
| Drainage | 28 | 1,398.43 | 25 | 1,383.70 |

The framework applies each precomputed count through `max_placements`.
These alternatives have **no dollar cap**. Costs can exceed $87,990.
For example, compare `area_matched_340` with `area_matched_590` in
the first study. They cover the same 29 units, while public payments
differ. The land can change when the targeting rule or inventory ID changes.

## Prior use

For each targeting rule, compare `*_prior_329` or `*_prior_340` with
the corresponding `*_budget_329` or `*_budget_340` from the
[equal-budget run](readme.md). Each program has its own $87,990 cap.
A practice already in use cannot earn new credit. All 309 units still
produce baseline loads. There is no prior-use scenario for 590.

| Practice | ID 1 excluded | ID 1 eligible | ID 2 excluded | ID 2 eligible |
|---|---:|---:|---:|---:|
| No-till | 185 | 124 | 193 | 116 |
| Cover crops | 27 | 282 | 22 | 287 |

[prior_use.csv](prior_use.csv) records one row per parent ID. In
`prior_329_2`, for example, 1 means prior no-till in the second scenario
and 0 means available. The CSV transcribes the complement of
`available_329_pids` and `available_340_pids` in block 1 of the archived
[24-program comparison](../research/demonstration/programs.md) (Cost 06a,
`review/offers.csv.gz`, seed 12701). The original simulation used
[six-county adoption proxies](../research/pilot/readme.md#d24-and-d26--how-a-plan-is-built)
of about 59.81% and 7.00%. These are illustrative scenarios. Actual
field histories are unknown.

Only available pairs are in the four `eligible_<CPS>_<ID>` tables in
`parcels.gpkg`. Each table is fixed across the three rules within its
scenario. The framework draws from the eligible pool. This changes the
order of offers relative to the unrestricted program, even under the
same seed. The contrast includes both exclusion and the resulting change
in placement. Use archived plans for the historical skip-in-place test.

## Read the outputs

Open `report/decision_report.json` in each output directory. Compare
`evaluated_implementation` for spending, placement counts and stop reasons.
For total phosphorus see `metrics` → `TP_export` → `1` → `change`. A
negative change is less annual crop-source export. Detailed inventories
and records are in `runs/<name>/stream.sqlite`.

Each program uses two load maps, two response profiles per map and two
replicates per combination. That gives 120 evaluations per study and 240
across both. Each study sees **one inventory per program**. A zero
between-inventory variance within either report follows from this design.
The two IDs share maps and response profiles and cannot establish
independent replication precision. Rerun the original equal-budget
study separately if needed for comparison.

## Change the inputs

The studies are ready to use as supplied. The [optional preparation
utility](../tools/enrollment.py) derives counts
from uncapped `BMPStrategy` orders, checks matching field IDs and areas
across practices, and translates the CSV into native eligibility tables.
The annual studies perform selection, payment accounting and evaluation.

After changing the physical seed, weights, field geometry, area limit
or prior-use flags, regenerate the study inputs. Keep the same two original
IDs. For example, create a new folder for a 1,000-acre comparison.

```bash
python -m examples.east_fork.tools.enrollment outputs/fivemile_1000_inputs --area-acres 1000
basin-bmp-run outputs/fivemile_1000_inputs/study_enrollment_1.yaml outputs/fivemile_1000_1
basin-bmp-report outputs/fivemile_1000_1
```

Repeat for ID 2. To use edited inputs, pass `--source` with a copy of
this folder containing the updated [study.yaml](study.yaml),
[evaluation.yaml](evaluation.yaml) and its assets. Run the new folder's
`study.yaml` for the corresponding unrestricted budgets. New seeds change
the orders. Add `--redraw-masks` to update prior-use flags for a changed seed, or supply a new CSV.
The default 1,400-acre counts apply only to the supplied design. Verify
them after dependency changes with
`python -m pytest examples/east_fork/tests/test_enrollment.py`.
