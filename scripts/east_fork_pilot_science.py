"""Cross the Fivemile inventories with common response assumptions and persistent source variation."""

from contextlib import closing
import sqlite3

import numpy as np
import pandas as pd
import yaml

from scripts.east_fork_matched import CODES, quantile_mean
from scripts.east_fork_pilot_plans import stream
from scripts.east_fork_practice_study import responses
from scripts.east_fork_source_transfer import STAT, control_rates
from scripts.east_fork_sources import POLLUTANTS


PATHS = ("surface", "shallow subsurface", "deep subsurface")
CASES = ("statistical", "mapped", "plet_surface", "shared_load", "linked_response")
STOCHASTIC = STAT.parent / "stochastic"


def assumptions():
    """Align fixed means, symmetric response ranges and the two source dependence cases.

    Returns
    -------
    tuple
        Path rates, source quantiles normalized to unit expectation, efficiency
        comparison, control failure settings and adverse shallow TP sensitivity.
    """
    rates = control_rates().loc[list(POLLUTANTS), list(PATHS)]
    curves = []
    with closing(sqlite3.connect((STOCHASTIC / "parcels.gpkg").as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        for row in db.execute("SELECT * FROM input_pollutant_load_rate"):
            row = dict(row)
            mean = quantile_mean(row)
            if row["pid"] is not None or row["units"] != "kg/ha/year" or mean <= 0:
                raise ValueError("Expected a positive mean for each aggregate source control")
            points = [(0., row["min"]), (1., row["max"])]
            points += [(int(k[1:]) / 100, v) for k, v in row.items()
                       if k.startswith("p") and k[1:].isdigit() and v is not None]
            for q, x in sorted(points):
                curves.append(dict(pollutant=row["pollutant"], probability=q, original=float(x),
                                   original_mean=mean, multiplier=float(x) / mean))
    curves = pd.DataFrame(curves)
    if set(curves.pollutant) != set(POLLUTANTS) or curves.duplicated(["pollutant", "probability"]).any():
        raise ValueError("Expected one complete curve per pollutant")
    keys = ["cps", "pollutant", "pathway"]
    tables = responses()
    bounds = pd.read_csv(STOCHASTIC / "bmp_efficiency.csv").set_index(keys)
    table = tables["control"].set_index(keys)[["value"]].join(bounds[["mean", "min", "max"]], validate="1:1")
    table["plet_surface"] = tables["plet_surface"].set_index(keys).value
    table["radius"] = np.minimum(table.value - table["min"], table["max"] - table.value)
    if (not np.isfinite(table).all().all() or (table.radius < 0).any() or (table["max"] > 1).any()
            or (table["min"] < -1).any() or not np.allclose(table.value, table["mean"])):
        raise ValueError("Expected aligned physical bounds and nominal control responses")
    adverse = float(table.at[(340, "TP", PATHS[1]), "min"])
    experiment = yaml.safe_load((STOCHASTIC / "evaluation.yaml").read_text(encoding="utf-8"))["experiment"]
    failure = experiment["parameter_draws"]["bmp_fail_rate"]
    retained = yaml.safe_load((STOCHASTIC / "formulation.yaml").read_text(encoding="utf-8"))["bmp_fail_reduction"]
    if (failure["distribution"] != "uniform" or not 0 <= failure["low"] < failure["high"] <= 1
            or not 0 <= retained <= 1 or adverse >= 0):
        raise ValueError("Unexpected statistical failure or shallow phosphorus settings")
    return rates, curves, table, (failure["low"], failure["high"], retained), adverse


def draws(design, block, settings):
    """Draw regional quantities once per column, with no dependence on inventory or replicate.

    Parameters
    ----------
    design : Design
        Pilot design.
    block : int
        Independent experiment.
    settings : tuple
        Reconciled source and practice inputs.

    Returns
    -------
    pandas.DataFrame
        Shared draws with stable parameter IDs and annual expected performance.
    """
    _, curves, table, (low, high, retained), _ = settings
    m = design.parameters
    p = stream(design, block, 3).uniform(low, high, m)
    data = dict(block=block, parameter=np.arange(1, m + 1), failure_probability=p,
                performance=1 - p * (1 - retained))
    for k, pol in enumerate(POLLUTANTS):
        curve = curves.loc[curves.pollutant == pol]
        data[f"shared_{pol}"] = np.interp(stream(design, block, 4, k).random(m),
                                         curve.probability, curve.multiplier)
        for j, path in enumerate(PATHS):
            # Couple ranks within a pathway only. Keep the cover crop realization
            # identical so any change to its contrast comes from the comparator.
            common = stream(design, block, 5, 340, k, j).uniform(-1., 1., m)
            for code in CODES:
                row = table.loc[(code, pol, path)]
                independent = common if code == 340 else stream(design, block, 5, code, k, j).uniform(-1., 1., m)
                data[f"e_{code}_{pol}_{j}"] = row.value + row.radius * independent
                data[f"linked_{code}_{pol}_{j}"] = row.value + row.radius * common
    return pd.DataFrame(data)


def local_loads(design, block, fields, curves, pol):
    """Sample one normalized background per unit, shared by every paired option.

    Parameters
    ----------
    design : Design
        Pilot design.
    block : int
        Independent experiment.
    fields : pandas.DataFrame
        All candidate units in pid order.
    curves : pandas.DataFrame
        Base quantile curves.
    pol : str
        Pollutant code.

    Returns
    -------
    numpy.ndarray
        Inventory by parameter by conditional replicate by unit load multipliers.
    """
    curve = curves[curves.pollutant == pol]
    k = POLLUTANTS.index(pol)
    data = np.empty((design.inventories, design.parameters, design.replicates, len(fields)))
    for i, row in enumerate(data, 1):
        for j, cell in enumerate(row, 1):
            u = stream(design, block, 6, k, i, j).random(cell.shape)
            cell[:] = np.interp(u, curve.probability, curve.multiplier)
    return data


def grids(design, block, fields, masks, settings, parameters, pol):
    """Evaluate linear one-practice annual changes with exact transient averaging.

    Parameters
    ----------
    design : Design
        Pilot design.
    block : int
        Independent experiment.
    fields : pandas.DataFrame
        Complete candidate area and drainage table.
    masks : dict
        Inventory by field masks keyed by rule, limit and CPS.
    settings : tuple
        Control rates, source curves, response envelope and performance assumptions.
    parameters : pandas.DataFrame
        One shared draw per column.
    pol : str
        Constituent under consideration.

    Returns
    -------
    tuple
        Plan grids indexed by case, rule, limit and CPS plus the first local source draw.
    """
    rates, curves, table, _, adverse = settings
    base = rates.loc[pol].to_numpy()
    local = local_loads(design, block, fields, curves, pol)
    common = parameters[f"shared_{pol}"].to_numpy()[None, :, None]
    performance = parameters.performance.to_numpy()[None, :, None]
    area, tile = fields.crop_ha.to_numpy(), fields.tile_crop_ha.to_numpy()
    gains = {}
    for code in CODES:
        coeff = parameters[[f"e_{code}_{pol}_{k}" for k in range(3)]].to_numpy()
        coupled = parameters[[f"linked_{code}_{pol}_{k}" for k in range(3)]].to_numpy() * base
        benefit = coeff * base
        gains[code] = (benefit.sum(axis=1)[None, :, None], benefit[:, 0][None, :, None],
                       benefit[:, 1][None, :, None], base[0] * table.at[(code, pol, PATHS[0]), "plet_surface"],
                       coupled.sum(axis=1)[None, :, None])
    result = {}
    for key, selected in masks.items():
        code = key[-1]
        whole, surface, shallow, plet, linked = gains[code]
        total = np.einsum("imrf,if->imr", local, selected * area)
        mapped = np.einsum("imrf,if->imr", local, selected * tile)
        result[("statistical", *key)] = performance * total * whole
        result[("linked_response", *key)] = performance * total * linked
        result[("mapped", *key)] = performance * (total * surface + mapped * shallow)
        result[("plet_surface", *key)] = performance * total * plet
        # All replicates agree when the loading draw is also regional.
        shared = performance * (selected * area).sum(axis=1)[:, None, None] * common * whole
        result[("shared_load", *key)] = np.broadcast_to(shared, total.shape)
        if pol == "TP" and code == 340:
            result[("adverse", *key)] = performance * (total * surface + mapped * base[1] * adverse)
        if (mapped > total + 1e-7).any():
            raise ValueError("Mapped source exposure exceeds total")
    return result, local[0, 0, 0].copy()


def integrated_rates(settings, pol, case, code):
    """Integrate the assumed independent responses, transient events and normalized loads.

    Parameters
    ----------
    settings : tuple
        Aligned annual source rates, efficiency limits and failure settings.
    pol : str
        Pollutant code.
    case : str
        Response and loading sensitivity.
    code : int
        Practice code.

    Returns
    -------
    tuple
        Reduction in kg/yr per crop hectare and incremental reduction per mapped
        hectare. Multiply by actual enrolled hectares to average over science
        without sampling it. The distribution of plans still requires sampling.
    """
    rates, _, table, (low, high, retained), adverse = settings
    scale = 1 - .5 * (low + high) * (1 - retained)
    intensity = rates.loc[pol]
    nominal = np.array([table.at[(code, pol, path), "value"] for path in PATHS])
    if case in ("statistical", "shared_load", "linked_response"):
        return scale * intensity.dot(nominal), 0.
    if case == "plet_surface":
        return scale * intensity.iloc[0] * table.at[(code, pol, PATHS[0]), "plet_surface"], 0.
    if case == "mapped" or (case == "adverse" and pol == "TP" and code == 340):
        shallow = adverse if case == "adverse" else nominal[1]
        return scale * intensity.iloc[0] * nominal[0], scale * intensity.iloc[1] * shallow
    raise ValueError("Unsupported response case for this practice and pollutant")
