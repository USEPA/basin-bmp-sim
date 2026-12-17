"""Prepare the matched and prior-use inputs that accompany Fivemile decision studies.

Generate no funded plans and run no evaluations. Each block gets a new
whole-field count and explicit prior-use lists for its original inventory IDs.
"""

import argparse
from decimal import Decimal
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

import yaml

from basin_bmp_sim.config.strategy import absolute_strategy_paths
from basin_bmp_sim.config.study import prepare_study
from scripts.prepare_east_fork_enrollment import IDS, INPUTS, SOURCE, prepare


DECISIONS = SOURCE.parent / "science" / "decisions"
CASES = ("stochastic", "combined", "clustered", "susceptible")


def _write(path, config):
    """Write relative study inputs as ordinary framework YAML.

    Parameters
    ----------
    path : pathlib.Path
        New or staged input file.
    config : dict
        Settings for a single study, evaluation or formulation.
    """
    path.write_text(yaml.safe_dump(config, sort_keys=False), encoding="utf-8")


def prepare_blocks(output, masks=None):
    """Recalculate acreage counts for each block using its native seed schedule.

    Parameters
    ----------
    output : pathlib.Path
        New output directory for the prepared inputs.
    masks : sequence of pathlib.Path, optional
        One prior-use CSV per block, in order. The default uses the two
        archived sets for the supplied study designs.
    """
    if output.exists():
        raise FileExistsError(output)
    if masks is None:
        masks = [SOURCE / "prior_use.csv", DECISIONS / "prior_use_block_2.csv"]
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as tmp:
        stage = Path(tmp)
        ready = stage / "blocks"
        ready.mkdir()
        schedules, models = [], {}
        base = yaml.safe_load((SOURCE / "evaluation.yaml").read_bytes())
        _, _, reference, _, _ = prepare_study(SOURCE / "study.yaml", stage / "reference")
        expected = {s["name"]: yaml.safe_load(s["inline_strategy"]) for s in reference["strategies"]}
        for case in CASES:
            path = DECISIONS / f"study_{case}.yaml"
            _, _, plan, _, _ = prepare_study(path, stage / "check")
            # The enrollment helper reads the original budget defaults. Never
            # pair them with a changed price, placement rule or physical root.
            actual = {}
            for row in plan["strategies"]:
                strategy = Path(row["strategy"])
                cfg = yaml.safe_load(strategy.read_bytes())
                actual[row["name"]] = absolute_strategy_paths(cfg, strategy.parent)
            if actual != expected:
                raise ValueError(f"Match all {case} strategies to the equal-budget study before preparing blocks")
            schedules.append(plan["replication_seeds"])
            evpath = Path(plan["evaluation"])
            ev = yaml.safe_load(evpath.read_bytes())
            model = evpath.parent / ev.pop("input_files")["model_config"]
            if ev != {k: v for k, v in base.items() if k != "input_files"}:
                raise ValueError(f"Unpaired scientific settings for {case}")
            cfg = yaml.safe_load(model.read_bytes())
            for key in ("domain", "parcels", "outlets", "bmp_efficiency"):
                asset = (model.parent / cfg[key]).resolve(strict=True)
                if asset.parent != SOURCE or asset.name not in INPUTS:
                    raise ValueError(f"Unexpected asset for {case}: {asset}")
                cfg[key] = asset.name
            models[case] = cfg
        schedule = schedules[0]
        if any(s != schedule for s in schedules) or len(masks) != len(schedule):
            raise ValueError("Use the same block schedule for all cases and one prior-use CSV per block")
        source = stage / "source"
        source.mkdir()
        for name in INPUTS:
            shutil.copyfile(SOURCE / name, source / name)
        budget = yaml.safe_load((SOURCE / "study.yaml").read_bytes())
        for seeds, mask in zip(schedule, masks, strict=True):
            block = ready / f"block_{seeds['index']}"
            physical, = set(seeds["strategy_base_seeds"].values())
            budget["strategy_defaults"]["base_seed"] = physical
            _write(source / "study.yaml", budget)
            base["evaluation_base_seed"] = seeds["evaluation_base_seed"]
            draws = base["experiment"]["parameter_draws"]
            draws["landscape_seed"]["values"] = seeds["crossed_values"]["landscape_seed"]
            _write(source / "evaluation.yaml", base)
            shutil.copyfile(mask, source / "prior_use.csv")
            prepare(source, block, Decimal("1400"))
            for case, model in models.items():
                formulation = f"formulation_{case}.yaml"
                _write(block / formulation, model)
                for rid in IDS:
                    study = yaml.safe_load((block / f"study_enrollment_{rid}.yaml").read_bytes())
                    ev = yaml.safe_load((block / f"evaluation_enrollment_{rid}.yaml").read_bytes())
                    ev["input_files"]["model_config"] = formulation
                    study["evaluation"] = f"evaluation_{case}_{rid}.yaml"
                    _write(block / study["evaluation"], ev)
                    _write(block / f"study_{case}_{rid}.yaml", study)
            # Retain only the eight enrollment studies and the inputs they use.
            for path in block.glob("*_enrollment_*.yaml"):
                path.unlink()
            for name in ("study.yaml", "evaluation.yaml", "formulation.yaml"):
                (block / name).unlink()
        ready.rename(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--masks", type=Path, nargs="+", help="Prior-use CSVs in block order")
    args = parser.parse_args()
    prepare_blocks(args.output.resolve(), args.masks)
