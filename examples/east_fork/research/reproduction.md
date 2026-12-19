# Reproduce and verify the East Fork experiments

Start from the repository root. Use a fresh environment and a new output
directory for each run. Keep the checkout for the data and optional preparation and analysis tools.
To check the installed package, clear any existing `PYTHONPATH` setting.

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

The printed path should be under the environment's `site-packages`.
Clearing pytest's project path override keeps the tests on that installation.
The tests include real studies with reduced designs and small fixtures.
Run the four [original controls](../readme.md#four-original-controls) separately.
For each study, pass its YAML to `basin-bmp-run` and its output directory to
`basin-bmp-report`. For example, the first control has six annual evaluations.

```bash
basin-bmp-run examples/east_fork/statistical/deterministic/study.yaml outputs/control
basin-bmp-report outputs/control
python -m examples.east_fork.tools.verify outputs/control > outputs/control_runs.csv
```

The other three controls have 3,000, 3 and 12 evaluations, respectively.
The [36-evaluation preview](../watershed/readme.md)
checks execution on a smaller grid. Keep all four controls separate from
the crop-only pilot. The original controls cover 38.03% of the watershed.

## What each step does

The [experiment matrix](../evidence/experiment_matrix.csv) links each
question to its inputs, outputs and [assumptions](../evidence/decision_register.csv).
The annual model supplies baseline and scenario exports and their signed
change. The [optional tools](workflows.md) prepare ordinary study files
and summarize verified records. Use the installed commands for every
annual run and standard report. See the [default list](../studies.csv) and
[research catalog](studies.csv) for evaluation counts and retention levels.

| Experiment and commands | Preparation and checks outside the annual model |
|---|---|
| [Source balance](../science/sources/readme.md) and [sediment delivery](../delivery.md) | Prepare zero-placement controls or replay the same 20 cover crops. Reconcile source and outlet diagnostics and check the HUC adjustment once. |
| [Whole hosts](../science/matched/readme.md) and [model substitutions](../science/transport/readme.md) | Hold ten hosts fixed. Compare retained changes as pathway, efficiency and source assumptions change. |
| [Cropped hosts](../practices/readme.md) and [practice sequences](../practices/stacks.md) | Prepare partial exposure, adverse response, order and performance cases. Weight conditional outcomes only after the model evaluates each state. |
| [Budget](../equal_budget/readme.md) and [matched land and prior use](../equal_budget/enrollment.md) | Prepare weights, whole-field counts and eligibility. The packaged generator selects the actual fields and applies the payment cap where specified. |
| [Pilot](../pilot/readme.md) and [load controls](../science/controls/readme.md) | Reuse physical plans across eight cases. Check mapped loads, pathway shares and shallow phosphorus exposure against detailed replays. |
| [Waterway](../science/waterway/readme.md), [twelve sites](../science/load_contact/readme.md) and [wetland](../science/wetland/readme.md) | Supply contact scenarios and network inputs. Check eligible, bypassed and treated mass at the applicable reporting points. |
| [Decisions](../science/readme.md) and [funding](../science/economics.md) | Separate fixed-treatment accounting from regenerated enrollment. Report paired uncertainty, rankings and cost per kilogram from retained results. |
| [Field costs](../practices/field_costs.md) and [structural costs](../practices/structural_costs.md) | Price recorded quantities. A quote or a change in payment alone supplies no new pollutant observation. |

## Trace an annual result

For fresh generation, run the [budget study](../equal_budget/readme.md)
directly. For a saved-inventory check, run this smaller pilot. It preserves
all 309 units and 24 programs, with two inventories per program and two load
maps. One response profile and one replicate suffice for a replay check.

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

For the equivalent PowerShell loop, see the [pilot workflow](workflows.md).
The eight main cases in this reduced replay yield 2,160 pollutant rows,
including 144 fixed-case values. Diagnostic replays supply no new independent
draws.

1. The read-only review checks study and run manifests, configuration
   snapshots, databases and summaries through the installed readers. It
   lists one row per strategy run and counts replication children once.
   Write its CSV outside the completed study.
2. For a pilot, `--replay-plans` also checks the saved sources against the
   fixed study. It regenerates all 48 plans for this design from the exact
   `generation/<id>.yaml` settings and compares each complete inventory.
   The shared strategy describes the domain. The count or eligibility can
   differ by draw.
3. Select a row of `outputs/pilot/evaluations.csv`. Match the case and
   `run_manifest_sha256` to the index. The strategy name combines rule,
   limit and practice code. In that run, select the inventory, parameter
   set, replicate, pollutant and outlet 1. The inventory hash identifies
   the physical record. Avoided kg/yr equals baseline minus scenario.
4. Compare the fixed case and the direct rerun on these same keys, field
   IDs, payments and model values. Output paths and execution metadata
   can change on a rerun. Summary-only controls retain aggregates.
   Choose [detailed retention](../docs/watershed_reference.md#choose-saved-detail-before-a-larger-run)
   before running if individual records are needed.

## Compare historical results separately

Use the [archive command](workflows.md) to check the original
[Cost 06 results](../demonstration/archive_check.md). A historical queue filtered after sampling can differ from
a fresh draw among eligible fields. Start a new [decision comparison](../science/readme.md)
for re-enrollment. Keep prior results and their Monte Carlo errors with
their original design. A replay supplies no additional independent draws.
