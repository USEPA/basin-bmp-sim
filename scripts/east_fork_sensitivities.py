"""Audit the annual evaluator's spatial experiments and paired practice rankings."""

import numpy as np
import pandas as pd

from basin_bmp_sim.outputs.retained_evaluations import load_retained_stream_results
from scripts.east_fork_framework_inputs import PATHWAYS, SENSITIVITIES
from scripts.east_fork_framework_results import enrolled_loads, scientific_draws
from scripts.east_fork_source_transfer import control_rates
from scripts.east_fork_sources import _close
from scripts.east_fork_susceptibility import _background


def _replay(folder, case, evaluations, seeds):
    """Require diagnostic replays to recover the corresponding program results.

    Parameters
    ----------
    folder : pathlib.Path
        Completed pilot studies.
    case : str
        Scientific assumption under audit.
    evaluations : pandas.DataFrame
        Outcomes of the main studies.
    seeds : list of int
        Persistent maps in study order.

    Returns
    -------
    pandas.DataFrame
        One copy of each unique pre-treatment map.
    """
    reference = evaluations.loc[(evaluations.case == case) & (evaluations.rule == "uniform")
                                & (evaluations.limit == "matched") & (evaluations.cps == 340)]
    expected = reference.set_index(["inventory", "landscape_seed", "pollutant"], verify_integrity=True)
    results = load_retained_stream_results(folder / f"audit_{case}" / "runs/uniform_matched_340")
    draws = scientific_draws(results, seeds, 0)
    maps, observed = {}, set()
    for record in results.records:
        seed = draws[record["parameter_set_id"]]["landscape_seed"]
        fields = _background(record["diagnostics"]["tables"], seed, maps)
        for pol, total in fields.mass_kg_yr.groupby(level="pollutant").sum().items():
            key = (record["realization_id"], seed, pol)
            if key in observed or key not in expected.index:
                raise ValueError(f"Unpaired {case} replay")
            observed.add(key)
            original = expected.loc[key]
            pair = record["values"][pol + "_export"]["1"]
            if (original.inventory_sha256 != record["inventory_sha256"]
                    or original.public_usd != record["total_cost_usd"]
                    or original.evaluation_seed != record["evaluation_seed"]):
                raise ValueError(f"Changed plan, price or evaluation seed in {case} replay")
            _close([total, pair["baseline"], pair["scenario"]],
                   [original.baseline_kg_yr, original.baseline_kg_yr, original.scenario_kg_yr], case)
    if observed != set(expected.index):
        raise ValueError(f"Incomplete {case} replay")
    return pd.concat([maps[str(s)].assign(landscape_seed=str(s)) for s in seeds]).reset_index()


def _check_map(case, fields, independent, area):
    """Verify the field mass budget before examining practice effects.

    Parameters
    ----------
    case : str
        Sensitivity identifier.
    fields, independent : pandas.DataFrame
        New and reference background pathway ledgers.
    area : pandas.Series
        Field hectares indexed by string parcel ID.
    """
    keys = ["landscape_seed", "pid", "pollutant"]
    paths = fields.set_index(keys + ["pathway"], verify_integrity=True).sort_index()
    original = independent.set_index(keys + ["pathway"], verify_integrity=True).sort_index()
    if (not paths.index.equals(original.index) or fields.mass_kg_yr.lt(0).any()
            or not np.isfinite(fields.mass_kg_yr).all()):
        raise ValueError(f"Invalid {case} field map")
    _close(fields.mass_kg_yr, fields.load_rate_kg_ha_yr * fields.pid.map(area), "rate times area")
    by_field = fields.groupby(keys).mass_kg_yr
    mass = by_field.sum()
    total = by_field.transform("sum")
    positive = total > 0
    if not fields.loc[~positive, "mass_fraction"].isna().all():
        raise ValueError("Undefined pathway shares expected for zero load")
    _close(fields.loc[positive, "mass_fraction"], fields.mass_kg_yr[positive] / total[positive],
           "pathway fractions")
    if case == "paths_uniform":
        rates = control_rates().sum(axis=1)
        _close(fields.groupby(keys).load_rate_kg_ha_yr.sum(), mass.index.get_level_values("pollutant").map(rates),
               "uniform field totals")
    elif case in PATHWAYS:
        _close(mass, independent.groupby(keys).mass_kg_yr.sum(), "unchanged field totals")
    else:
        # A regional or neighborhood draw can change mass, but not its split.
        rates = control_rates()
        nominal = rates.div(rates.sum(axis=1), axis=0).stack()
        observed = paths.mass_fraction.dropna()
        _close(observed, nominal.reindex(observed.index.droplevel([0, 1])), "fixed split under spatial sharing")
        if case == "regional":
            totals = fields.groupby(keys).load_rate_kg_ha_yr.sum()
            _close(totals, totals.groupby(level=[0, 2]).transform("first"), "regional rates")
    sediment = fields.loc[(fields.pollutant == "TSS") & (fields.pathway != "surface")]
    _close(sediment.mass_kg_yr, 0., "surface-only TSS")


def _threshold(evaluations, enrolled):
    """Check the nominal one-third break-even against the actual paired exports.

    Parameters
    ----------
    evaluations, enrolled : pandas.DataFrame
        Program reductions and native background masses on enrolled fields.

    Returns
    -------
    pandas.DataFrame
        Matched cover crop minus nutrient management TN by plan and map.
    """
    keys = ["case", "rule", "inventory", "landscape_id", "landscape_seed"]
    select = (evaluations.case.isin(enrolled.case.unique()) & evaluations.limit.eq("matched")
              & evaluations.pollutant.eq("TN") & evaluations.cps.isin([340, 590]))
    values = evaluations[select].pivot(index=keys, columns="cps", values="avoided_kg_yr")
    selected = enrolled[(enrolled.limit == "matched") & (enrolled.pollutant == "TN")]
    result = selected.loc[selected.cps == 340, keys + ["enrolled_kg_yr", "deep_kg_yr"]].set_index(keys)
    if not result.index.is_unique or set(values.index) != set(result.index):
        raise ValueError("Incomplete matched TN comparison")
    result["difference_kg_yr"] = values[340] - values[590]
    total = result.enrolled_kg_yr
    result["deep_fraction"] = result.deep_kg_yr / total.where(total > 0)
    # Independent identity for the nominal coefficients on identical land.
    # Only the annual model's retained changes determine the winner.
    _close(result.difference_kg_yr, .05 * total - .15 * result.deep_kg_yr, "matched TN contrast")
    delta = result.difference_kg_yr
    result["winner"] = np.select([total == 0, delta > 1e-9, delta < -1e-9],
                                 ["no_mass", "340", "590"], default="tie")
    return result.reset_index()


def summarize_sensitivities(folder, evaluations, details, independent, enrolled, seeds):
    """Save audit records separately from the paired scientific evaluations.

    Parameters
    ----------
    folder : pathlib.Path
        Staged pilot with completed program and replay results.
    evaluations, details : pandas.DataFrame
        Annual evaluations and common physical plans.
    independent, enrolled : pandas.DataFrame
        Reference ledgers for independent field rates and fixed pathway shares.
    seeds : list of int
        Exact map identifiers in experiment order.
    """
    area = pd.read_csv(folder / "fields.csv", dtype={"pid": str}).set_index("pid").crop_ha
    maps, totals = [], [enrolled.assign(case="loads")]
    for case in SENSITIVITIES:
        fields = _replay(folder, case, evaluations, seeds)
        _check_map(case, fields, independent, area)
        maps.append(fields.assign(case=case))
        totals.append(enrolled_loads(fields, details).assign(case=case))
    ledgers = pd.concat(maps, ignore_index=True)
    loads = pd.concat(totals, ignore_index=True)
    _threshold(evaluations, loads).to_csv(folder / "tn_threshold.csv", index=False)
    ledgers.to_csv(folder / "sensitivity_pathways.csv.gz", index=False, compression={"method": "gzip", "mtime": 0})
    loads.to_csv(folder / "sensitivity_enrolled.csv.gz", index=False, compression={"method": "gzip", "mtime": 0})
