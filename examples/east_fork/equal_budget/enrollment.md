# Which fields can participate in Fivemile Creek?

To isolate practice performance, treat identical fields up to 1,400 acres.
To test eligibility, exclude assumed prior users under an $87,990 public
cap. The nine matched and six prior-use programs share the [equal-budget
study's](readme.md) 309 crop units, FY 2025 county rates and annual model.

## Run both inventory IDs

Run from the repository root after installation. Choose fresh output
directories for the two sets of results.

```bash
basin-bmp-run examples/east_fork/equal_budget/study_enrollment_1.yaml outputs/fivemile_enrollment_1
basin-bmp-report outputs/fivemile_enrollment_1
basin-bmp-run examples/east_fork/equal_budget/study_enrollment_2.yaml outputs/fivemile_enrollment_2
basin-bmp-report outputs/fivemile_enrollment_2
```

The [first](study_enrollment_1.yaml) and [second](study_enrollment_2.yaml)
studies each run all 15 alternatives. Keep `n_realizations: 2`.
`experiment.inventory_ids` selects the original ID and preserves pairing
with [study.yaml](study.yaml). Each ID needs its own field counts and
prior-use assumptions.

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
produce baseline loads. The budget grid leaves 590 unrestricted. A separate offer check below varies its eligibility.

| Practice | ID 1 excluded | ID 1 eligible | ID 2 excluded | ID 2 eligible |
|---|---:|---:|---:|---:|
| No-till | 185 | 124 | 193 | 116 |
| Cover crops | 27 | 282 | 22 | 287 |

[prior_use.csv](prior_use.csv) records one row per parent ID. In
`prior_329_2`, for example, 1 means prior no-till in the second scenario
and 0 means available. The flags use illustrative
[six-county adoption proxies](../fivemile/pilot/readme.md#d24-and-d26--how-a-plan-is-built)
of about 59.81% for no-till and 7.00% for cover crops. Actual field
histories are unknown.

**All three offer rules fund every eligible no-till unit.** Payments
round to $71,150 and $65,929 for IDs 1 and 2. Because the land is identical
within an ID, differences cannot establish better targeting. A lower cap
would leave some eligible fields unfunded.

The four `eligible_<CPS>_<ID>` tables in `parcels.gpkg` include only
eligible pairs. Each list stays fixed across rules. Drawing from this
smaller pool can change the order even with the same seed, so a comparison
with unrestricted enrollment includes both effects.

### When would nutrient management run out of eligible fields?

Before assuming all 309 units can sign a new contract, repeat the uniform
590 selection on the same two inventory IDs. The [offer check](../tests/test_crops.py)
first withholds 17 mapped fragments below 1 ha. Then it screens the remaining
fields for possible prior use. The size cutoff and the two exclusion rates
are stress tests. Neither is a measured adoption rate or an eligibility rule.

| Minimum ha | Prior-use probability | Eligible units | Mean funded ha | Mean payment |
|---:|---:|---:|---:|---:|
| 0 | 0% | 309 | 1,396.52 | $87,031.11 |
| 1 | 0% | 292 | 1,406.54 | $87,655.51 |
| 1 | 50% | 156 | 1,406.02 | $87,623.02 |
| 1 | 75% | 78 | 868.16 | $54,103.45 |

For each unit take the first eight bytes of the SHA-256 digest of the
UTF-8 text `fivemile-v1/590/{pid}`, with the decimal unit ID substituted.
Divide the unsigned big-endian value by 2⁶⁴ and exclude values below the
specified probability. Use the same mask for both inventory draws. Keep
all units in the source layer and generate fresh plans after changing
eligibility. Whole-field order explains why a smaller pool can use
slightly more of the $87,990 cap. At 75% both plans exhaust all 78 units.
Confirm contract histories, field boundaries and incremental treatment
before projecting adoption. The check only addresses enrollment.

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
independent replication precision. For the nine pure budget arms, use block 1 of the
[susceptibility study](../science/decisions/study_susceptible.yaml)
when available. Its three-target definition matches the portable control.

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
