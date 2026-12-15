"""Reproduce the offline Fivemile implementation and uncertainty experiment."""

import argparse
from dataclasses import asdict
import json
from pathlib import Path
import platform
from tempfile import TemporaryDirectory

import numpy as np
import pandas as pd

from scripts.east_fork_landscape import adoption_sensitivity
from scripts.east_fork_pilot_land import pilot_land
from scripts.east_fork_pilot_plans import AREA_HA, TARGETS, Design, candidate_table, plans
from scripts.east_fork_pilot_replay import replay
from scripts.east_fork_pilot_science import POLLUTANTS, assumptions, draws, grids
from scripts.east_fork_pilot_summary import KEY, TOLERANCE, describe, integrate, summarize


def _percentiles(folder, design):
    """Pool equal-sized grids for descriptive percentiles, one option at a time.

    Parameters
    ----------
    folder : pathlib.Path
        Temporary directory of stacked arrays indexed by their companion CSVs.
    design : Design
        Expected block and grid sizes.

    Returns
    -------
    pandas.DataFrame
        Percentiles of the simulated outcome in kg/yr.
    """
    rows = []
    for pol in POLLUTANTS:
        keys = pd.read_csv(folder / f"{pol}.csv")
        shape = (design.blocks, len(keys), design.inventories, design.parameters, design.replicates)
        path = folder / f"{pol}.bin"
        if path.stat().st_size != int(np.prod(shape)) * 8:
            raise ValueError("Incomplete simulation grid")
        # A regular file avoids keeping all outcomes in RAM or locking a Windows mapping.
        stride = int(np.prod(shape[2:]))
        with path.open("rb") as stream:
            for i, key in keys.iterrows():
                data = np.empty((design.blocks, stride))
                for b in range(design.blocks):
                    stream.seek((b * len(keys) + i) * stride * 8)
                    data[b] = np.fromfile(stream, count=stride, dtype="<f8")
                lo, mid, hi = np.percentile(data, [5, 50, 95])
                rows.append(dict(**key.to_dict(), p05=lo, p50=mid, p95=hi))
    return pd.DataFrame(rows)


def _simulate(out, folder, design, land, fields, budget, settings):
    """Replay the same physical alternatives across assumptions and collect block diagnostics.

    Parameters
    ----------
    out : pathlib.Path
        Fresh staging directory for report tables.
    folder : pathlib.Path
        Separate location for intermediate arrays.
    design : Design
        Experiment dimensions and seed.
    land : geopandas.GeoDataFrame
        Cropped units with projected geometry.
    fields : pandas.DataFrame
        Aligned areas, probabilities and costs.
    budget : int
        Single public cap in cents.
    settings : tuple
        Common scientific inputs.
    """
    levels, contrasts, inventories, ranks, counts, shared = [], [], [], [], [], []
    keys = {}
    sample, loads = {}, {}
    for block in range(1, design.blocks + 1):
        masks, details, order, included = plans(design, block, fields, budget)
        parameters = draws(design, block, settings)
        inventories.append(details)
        ranks.append(order)
        counts.append(included)
        shared.append(parameters)
        for pol in POLLUTANTS:
            results, first = grids(design, block, fields, masks, settings, parameters, pol)
            rows, pairs = describe(block, pol, results)
            integrate(block, pol, rows, pairs, details, settings)
            levels.extend(rows)
            contrasts.extend(pairs)
            if block == 1:
                keys[pol] = list(results)
                pd.DataFrame([(pol, *k) for k in results], columns=KEY).to_csv(folder / f"{pol}.csv", index=False)
                loads[pol] = first
                sample.update({(pol, *k): values[0, 0, 0] for k, values in results.items()})
            if list(results) != keys[pol]:
                raise ValueError("The set or order of scientific cases changed")
            with (folder / f"{pol}.bin").open("ab") as stream:
                for values in results.values():
                    np.asarray(values, dtype="<f8").tofile(stream)
        if block == 1:
            check = replay(out, land, fields, details, settings, parameters.iloc[0], loads, sample, seed=design.seed)
            check.to_csv(out / "replay.csv", index=False)
            pd.DataFrame(dict(pid=fields.pid, **loads)).to_csv(out / "replay_multipliers.csv", index=False)

    physical = pd.concat(inventories, ignore_index=True)
    inclusion = pd.concat(counts).groupby(["rule", "limit", "cps", "pid"], as_index=False).included.sum()
    inclusion["frequency"] = inclusion.included / (design.blocks * design.inventories)
    blocks, paired = pd.DataFrame(levels), pd.DataFrame(contrasts)
    summary, differences, prices = summarize(blocks, paired, _percentiles(folder, design), physical)
    for name, data in (("inclusion", inclusion), ("parameters", pd.concat(shared)), ("blocks", blocks),
                       ("paired_blocks", paired), ("summary", summary), ("paired", differences), ("costs", prices)):
        data.to_csv(out / f"{name}.csv", index=False)
    for name, data in (("plans", physical), ("orders", pd.concat(ranks))):
        data.to_csv(out / f"{name}.csv.gz", index=False, compression={"method": "gzip", "mtime": 0})


def run(output, design=Design(), keep_grids=False):
    """Generate a complete independent pilot report in a new directory.

    Parameters
    ----------
    output : pathlib.Path
        Destination which must not already exist.
    design : Design, optional
        Experiment sizes and seed.
    keep_grids : bool, optional
        Keep the raw little-endian arrays and row keys for further analysis.
    """
    output = Path(output).resolve()
    if output.exists():
        raise FileExistsError(f"Choose a new output directory, {output} exists")
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as tmp:
        out = Path(tmp) / "results"
        out.mkdir()
        folder = (out if keep_grids else Path(tmp)) / "grids"
        folder.mkdir()
        land = pilot_land()
        fields, budget = candidate_table(land)
        settings = assumptions()
        rates, curves, table, failure, adverse = settings
        manifest = dict(design=asdict(design), rng="PCG64", candidate_units=len(fields),
                        area_limit_ha=AREA_HA, public_limit_usd=budget / 100, reference="crop source, unit delivery",
                        thresholds_kg_yr=TARGETS, mean_mcse_tolerance_kg_yr=TOLERANCE, fraction_mcse_tolerance=.02,
                        failure_low=failure[0], failure_high=failure[1], retained=failure[2], adverse_tp=adverse,
                        grids_saved=keep_grids, python=platform.python_version(), numpy=np.__version__, pandas=pd.__version__)
        (out / "design.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        land.to_file(out / "fields.gpkg", layer="fields", engine="pyogrio", index=False)
        fields.to_csv(out / "fields.csv", index=False)
        adoption_sensitivity(fields.crop_ha.sum()).to_csv(out / "prior_use.csv", index=False)
        rates.to_csv(out / "rates.csv", index_label="pollutant")
        curves.to_csv(out / "source_curves.csv", index=False)
        table.to_csv(out / "responses.csv")
        _simulate(out, folder, design, land, fields, budget, settings)
        out.rename(output)


def main():
    """Parse the output directory and optional experiment sizes."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.ArgumentDefaultsHelpFormatter)
    parser.add_argument("output", type=Path, help="new output directory")
    for key, value in asdict(Design()).items():
        parser.add_argument("--" + key, type=int, default=value, help="pilot " + key)
    parser.add_argument("--keep-grids", action="store_true", help="retain raw arrays as well as summaries")
    args = vars(parser.parse_args())
    output, keep = args.pop("output"), args.pop("keep_grids")
    run(output, Design(**args), keep)
    print(f"Fivemile pilot saved in {output}")


if __name__ == "__main__":
    main()
