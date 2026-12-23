# Reproduce and verify the East Fork experiments

To verify the installed package, start from the repository root, clear
any existing `PYTHONPATH` and create a clean environment. Keep the
checkout for data and analysis tools.

```bash
python -m venv .venv
```

Activate with `.venv\Scripts\activate.bat` in Windows Command Prompt or
`source .venv/bin/activate` in Bash. Then run these commands.

```bash
python -m pip install .
python -m pip check
python -c "import basin_bmp_sim as b; print(b.__file__)"
python -m pytest -o pythonpath= -q examples/east_fork/tests scripts/test_documentation.py scripts/test_water_quality_integration.py
```

Check that the printed path is under the environment's `site-packages`.
The pytest override keeps the tests on that installation. The tests use
small fixtures and reduced studies. To check one of the [original controls](../readme.md#four-original-controls)
directly, run its six evaluations in a fresh output folder.

```bash
basin-bmp-run examples/east_fork/statistical/deterministic/study.yaml outputs/control
basin-bmp-report outputs/control
python -m examples.east_fork.tools.verify outputs/control > outputs/control_runs.csv
```

The [36-evaluation preview](../watershed/readme.md) checks the larger
statistical design on a short grid. Both cover the same 38.03% of East Fork.

## What each step does

The [experiment matrix](../evidence/experiment_matrix.csv) links questions
to [assumptions](../evidence/decision_register.csv). Use the [catalog](../studies.csv)
for report flags and the [batch example](readme.md#run-a-group) to run a group.
The installed model computes annual exports. The [optional tools](workflows.md)
prepare inputs or check results.

| Experiment and commands | Preparation and checks outside the annual model |
|---|---|
| [Source balance](../science/sources/readme.md) and [sediment delivery](../delivery.md) | Prepare zero-placement controls or replay the same 20 cover crops. Reconcile source and outlet diagnostics and check the HUC adjustment once. |
| [Livestock](../livestock/readme.md) | Check direct and receiving-field exports against operation budgets. Keep the pasture comparison separate. |
| [Whole hosts](../science/matched/readme.md) and [model substitutions](../science/transport/readme.md) | Hold ten hosts fixed. Compare retained changes as pathway, efficiency and source assumptions change. |
| [Cropped hosts](../practices/readme.md) and [practice sequences](../practices/stacks.md) | Prepare partial exposure, adverse response, order and performance cases. Weight conditional outcomes only after the model evaluates each state. |
| [Budget](../equal_budget/readme.md) and [matched land and prior use](../equal_budget/enrollment.md) | Prepare weights, whole-field counts and eligibility. The packaged generator selects the actual fields and applies the payment cap where specified. |
| [Pilot](../fivemile/pilot/readme.md) and [load controls](../science/controls/readme.md) | Reuse physical plans across eight cases. Check mapped loads, pathway shares and shallow phosphorus exposure against detailed replays. |
| [Waterway](../science/waterway/readme.md), [twelve sites](../science/load_contact/readme.md) and [wetland](../science/wetland/readme.md) | Supply contact scenarios and network inputs. Check eligible, bypassed and treated mass at the applicable reporting points. |
| [Decisions](../science/readme.md) and [funding](../science/economics.md) | Separate fixed-treatment accounting from regenerated enrollment. Report paired uncertainty, rankings and cost per kilogram from retained results. |
| [Field costs](../practices/field_costs.md) and [structural costs](../practices/structural_costs.md) | Price recorded quantities. A quote or a change in payment alone supplies no new pollutant observation. |

## Trace an annual result

To verify saved inventories, run the reduced pilot below. It retains 309
crop units and 24 programs with two inventories each, two maps, one
response profile and one repeat. For new enrollment, run the
[budget study](../equal_budget/readme.md).

```bash
set -e
python -m examples.east_fork.tools.cases pilot outputs/pilot --seed 12701 --inventories 2 --landscapes 2 --parameters 1 --replicates 1
while IFS=, read -r study out; do
    basin-bmp-run "outputs/pilot/$study" "outputs/pilot/$out"
done < <(tail -n +2 outputs/pilot/studies.csv)
python -m examples.east_fork.tools.cases pilot outputs/pilot --collect
python -m examples.east_fork.tools.verify outputs/pilot --replay-plans > outputs/pilot_runs.csv
basin-bmp-run outputs/pilot/inputs/study_fixed.yaml outputs/fixed_again
basin-bmp-report outputs/fixed_again
python -m examples.east_fork.tools.verify outputs/fixed_again > outputs/repeated_runs.csv
```

See the [pilot workflow](workflows.md#prepare-and-audit-the-fivemile-pilot)
for PowerShell. The eight main cases give 2,160 pollutant rows, including
144 fixed-case values. Diagnostic replays add no independent draws.

1. Check `pilot_runs.csv`. The verifier checks manifests, snapshots, databases and summaries, then indexes each strategy run once. Keep the CSV outside the study directory.
2. With `--replay-plans`, the verifier rebuilds all 48 plans from `generation/<id>.yaml` and checks each full inventory. Field counts and eligibility can vary by draw.
3. Pick a fixed-case row in `outputs/pilot/evaluations.csv`. Match `run_manifest_sha256` to the index. Within that run match inventory, parameter set, repeat, pollutant and outlet 1. Avoided kg/yr equals baseline minus scenario.
4. Use `repeated_runs.csv` to find the rerun. Compare field IDs, payments and model values on those same keys. Output paths and metadata may differ. Choose [detailed retention](../docs/watershed_reference.md#choose-saved-detail-before-a-larger-run) before running if individual records are needed.
