# Replay an inventory to check evaluator reproducibility

Use `audit_replay` when adding a model or investigating a result that changes with evaluation order or level of detail. It runs one physical inventory repeatedly with the same scientific seed. The audit checks every declared metric, location and quantity, including unpaired responses, paired baselines and signed changes.

## Try the independent evaluator

From the repository root, generate inventories in a new directory.

```bash
basin-bmp-generate examples/independent/strategy.yaml outputs/replay_inventories
```

Run this Python code from the same directory. For a saved ensemble, give `load_inventory_source` its completed inventory directory or a completed strategy run retaining the physical records.

```python
from pathlib import Path

from basin_bmp_sim.common.io import read_config
from basin_bmp_sim.config.evaluation import evaluation_input_paths, parse_evaluation
from basin_bmp_sim.execution.evaluation import load_evaluator_factory
from basin_bmp_sim.outputs.inventory_sources import load_inventory_source
from basin_bmp_sim.verification.replay import audit_replay

source = load_inventory_source("outputs/replay_inventories")
first, _ = source.read_inventory(source.ids[0])
second, _ = source.read_inventory(source.ids[1])
path = Path("examples/independent/evaluation.yaml").resolve()
config = read_config(path)
plan = parse_evaluation(config)
checks = audit_replay(
    first, load_evaluator_factory(plan.factory), plan.parameters,
    evaluation_input_paths(config, path.parent), plan.metrics, plan.base_seed,
    other_inventory=second,
)
for check in checks:
    print(check["code"], check["status"], check["message"])
```

Expect a pass for repeated calls, interleaving, fresh preparation and impact attribution. The independent evaluator lacks diagnostic tables, so that check returns `INFO`. With only one inventory, omit `other_inventory`. The interleaving check then reports `INFO` too.

## Interpret the findings

| Check | What it tests |
| --- | --- |
| `replay.repeat` | The same evaluator can reproduce the first response immediately. |
| `replay.interleaved` | Running another inventory between calls leaves the original response unchanged. The second inventory uses its own ordinary evaluation seed. |
| `replay.fresh` | A newly prepared evaluator reproduces the original response after the first evaluator closes. |
| `replay.impacts` | Requesting per-placement impacts preserves all scalar responses when a paired metric and an impact method are available. |
| `replay.diagnostics` | Requesting diagnostics preserves all scalar responses when that method is available. |
| `replay.assets` | If external inputs were declared, their file identities match before and after the audit. |

The first scalar mismatch raises `ValueError` with the check, inventory ID, seed, metric, location, quantity and both values. All comparisons default to exact numerical equality. For a model with documented numerical variation, use `rel_tol` and `abs_tol` following Python's `math.isclose` rule. A single absolute tolerance applies in each metric's own units. Keep it at zero when one threshold cannot be justified across those units.

For an experiment cell, supply the **resolved** parameters for its parameter set, including any sampled values, and pass the recorded `evaluation_seed` as `seed_override`. Replay compares newly calculated results with one another. An audit of historical results also requires the original model version and inputs and a comparison against the saved prediction.

The gateway validates detailed outputs under the [evaluator contract](model_integration.md). Replay checks agreement of the resulting scalar responses. It does not compare individual diagnostic table rows or establish scientific accuracy. Use trusted factories because replay executes model code. The gateway copies parameters and inventories, and the audit checks declared asset hashes. A file identity check cannot prevent a third-party evaluator from writing files.

For a study-wide test of call order and cleanup across configured parameter sets, use [evaluator acceptance](../src/basin_bmp_sim/verification/acceptance.py). For worker-count and completed-resume checks, use the existing [portability verification](../src/basin_bmp_sim/verification/portability.py) on a small study with enough work for multiple workers.

```bash
python -m basin_bmp_sim.verification.portability examples/independent/study.yaml outputs/replay_portability.json --workers 2
```

This compares serial and spawned results, checks that resuming a completed study preserves its files and verifies report publication. Interrupted-run recovery is covered separately by regression tests.
