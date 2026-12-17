"""Read verified Fivemile study records and compare programs on matched draws."""

from itertools import combinations
import json

import numpy as np
import pandas as pd

from basin_bmp_sim.outputs.retained_evaluations import load_retained_stream_results
from basin_bmp_sim.outputs.studies import load_completed_study
from scripts.east_fork_framework_inputs import SENSITIVITIES, SHARING
from scripts.east_fork_matched import CODES
from scripts.east_fork_pilot_plans import LIMITS, RULES, TARGETS


DRAW = ["inventory", "parameter_set_id", "replicate_id"]
OPTION = ["rule", "limit", "cps"]
CROSSED_COLUMNS = ["case", *OPTION, "pollutant", "levels", "response_sets", "component",
                   "variance", "fraction", "rms_within_factor_inventory_sd"]


def scientific_draws(results, seeds, responses):
    """Read exact map and response identities, including the fixed single-map case.

    Parameters
    ----------
    results : RetainedStreamResults
        Verified output of one strategy.
    seeds : list of int
        Ordered landscape seeds. Empty for the uniform fixed reference.
    responses : int
        Number of shared response profiles per map, zero for nominal effects.

    Returns
    -------
    dict
        Scientific coordinates keyed by the one-based framework parameter set ID.
    """
    sampled = results.manifest["sampled_parameters"]
    parameters = results.configuration.get("parameters", {})
    draws, profiles = {}, {}
    for level, seed in enumerate(seeds or [None]):
        for j in range(responses or 1):
            key = len(draws) + 1
            row = {**parameters, **sampled[str(key)]}
            profile = (row.get("response_seed"), row.get("bmp_fail_rate"))
            if (row.get("landscape_seed") != seed or profile != profiles.setdefault(j, profile)
                    or any((v is not None) != bool(responses) for v in profile)):
                raise ValueError("Unexpected Fivemile landscape or response pairing")
            # Nullable integer columns would round some uint64s in a float64 frame.
            draws[key] = dict(landscape_id=level + 1 if seeds else 0, response_id=j + 1 if responses else 0,
                              landscape_seed=str(seed) if seeds else "",
                              response_seed=str(profile[0]) if responses else "", bmp_fail_rate=profile[1] or 0.)
    if len(draws) != len(sampled):
        raise ValueError("Unexpected number of Fivemile scientific draws")
    return draws


def _comparisons():
    """Vary one enrollment, practice or prior-use assumption at a time.

    Yields
    ------
    tuple
        Comparison name and keys for the left and right options.
    """
    for limit in LIMITS:
        for rule in RULES:
            for a, b in combinations(CODES, 2):
                yield "practice", (rule, limit, a), (rule, limit, b)
        for code in CODES:
            for a, b in combinations(RULES, 2):
                yield "enrollment", (b, limit, code), (a, limit, code)
    for rule in RULES:
        for code in (329, 340):
            yield "prior_use", (rule, "prior", code), (rule, "budget", code)


def _describe(values):
    """Describe the observed ensemble, without assuming independent cells.

    Parameters
    ----------
    values : pandas.Series
        Annual reductions or paired differences, in kg/yr.

    Returns
    -------
    dict
        Count, arithmetic mean and empirical percentiles.
    """
    p05, p50, p95 = np.percentile(values, [5, 50, 95])
    return dict(n=len(values), mean=values.mean(), p05=p05, p50=p50, p95=p95)


def _paired(data):
    """Align by physical and scientific IDs before subtracting annual reductions.

    Parameters
    ----------
    data : pandas.DataFrame
        One record per practice, draw, pollutant and case.

    Yields
    ------
    dict
        Statistics of the left minus right reductions in a single study.
    """
    # Splitting a field's load cannot change its total. Spatial sharing
    # changes the draw itself, so each grouping needs its own baseline.
    source = data.case.where(data.case.isin(SHARING), "independent")
    uniform = data.case.isin(["fixed", "paths_uniform"])
    baseline = data.groupby([source.mask(uniform, "uniform"), data.landscape_id.mask(uniform, 0),
                             "pollutant"]).baseline_kg_yr
    if (baseline.max() - baseline.min()).gt(1e-7).any():
        raise ValueError("Unpaired Fivemile baseline loads within a landscape")
    for (case, pollutant), group in data.groupby(["case", "pollutant"]):
        by_draw = group.groupby(DRAW)
        if by_draw.evaluation_seed.nunique().ne(1).any():
            raise ValueError("Unpaired Fivemile evaluation seeds")
        grid = group.pivot(index=DRAW, columns=OPTION, values="avoided_kg_yr")
        if grid.isna().any().any():
            raise ValueError("Incomplete paired Fivemile experiment")
        target = TARGETS[pollutant]
        control = None
        if case in SENSITIVITIES:
            # Compare the exact same plans. Uniform rates have just one
            # control per plan, reused on each possible pathway map.
            control = "fixed" if case == "paths_uniform" else "loads"
            reference = data[(data.case == control) & (data.pollutant == pollutant)]
            keys = ["inventory"] if control == "fixed" else ["inventory", "landscape_seed"]
            ref = reference.pivot(index=keys, columns=OPTION, values="avoided_kg_yr")
            coordinates = group.drop_duplicates(DRAW).set_index(DRAW).reindex(grid.index).reset_index()
            aligned = ref.reindex(coordinates.set_index(keys).index).set_axis(grid.index)
            if aligned.isna().any().any() or not aligned.columns.equals(grid.columns):
                raise ValueError("Unpaired sensitivity reference")
        for kind, left, right in _comparisons():
            a, b = grid[left], grid[right]
            delta = a - b
            sensitivity = {}
            if control:
                nominal = aligned[left] - aligned[right]
                switch = ((delta > 1e-9) & (nominal < -1e-9)) | ((delta < -1e-9) & (nominal > 1e-9))
                sensitivity = dict(reference=control, strict_reversals=int(switch.sum()),
                                   mean_shift_kg_yr=(delta - nominal).mean())
            yield dict(case=case, pollutant=pollutant, comparison=kind, **sensitivity,
                       left="/".join(map(str, left)), right="/".join(map(str, right)),
                       **_describe(delta), win=(delta > 1e-9).mean(), tie=(delta.abs() <= 1e-9).mean(),
                       attainment_gap=(a >= target).mean() - (b >= target).mean())


def enrolled_loads(fields, details):
    """Sum untreated diagnostic mass on the whole units booked by each plan.

    Parameters
    ----------
    fields : pandas.DataFrame
        Packaged model diagnostics, one record per map, unit, pollutant and pathway.
    details : pandas.DataFrame
        Paired program inventories with their ordered field lists.

    Returns
    -------
    pandas.DataFrame
        Mass on enrolled units before any susceptibility, failure or removal.
        The same table applies to the load-only and stochastic studies.
    """
    keys = [*OPTION, "inventory"]
    # Sum in canonical field order so identical sets give identical mass even
    # when their offer sequences differ. The physical plans retain their order.
    details = details.reset_index(drop=True)
    joined = details[keys].assign(pid=details.ordered_pids.str.split().map(sorted)).explode("pid")
    if joined.duplicated(keys + ["pid"]).any():
        raise ValueError("Duplicate unit in a Fivemile plan")
    rows = []
    for level, (seed, group) in enumerate(fields.groupby("landscape_seed", sort=False), 1):
        by_field = group.pivot(index="pid", columns=["pollutant", "pathway"], values="mass_kg_yr")
        if by_field.isna().any().any() or not joined.pid.dropna().isin(by_field.index).all():
            raise ValueError("Incomplete Fivemile map for the enrolled units")
        # An empty plan has a single missing ID after explode and no source mass.
        selected = by_field.reindex(joined.pid, fill_value=0.).set_axis(joined.index)
        for pol in TARGETS:
            mass = selected[pol].groupby(level=0).sum()
            rows.append(details[keys].assign(
                landscape_id=level, landscape_seed=seed, pollutant=pol,
                surface_kg_yr=mass["surface"], shallow_kg_yr=mass["shallow subsurface"],
                deep_kg_yr=mass["deep subsurface"], enrolled_kg_yr=mass.sum(axis=1)))
    return pd.concat(rows, ignore_index=True)


def read_cases(folder, cases, strategies, details, *, response_cases=("stochastic",), pilot=None):
    """Check the retained studies and read signed changes and framework variance components.

    Parameters
    ----------
    folder : pathlib.Path
        Pilot directory containing one completed standard study per case.
    cases : sequence of str
        Names of the completed studies.
    strategies : list of dict
        Strategy entries shared by the main studies.
    details : pandas.DataFrame
        Booked enrollment decisions indexed by strategy and inventory ID.
    response_cases : sequence of str
        Studies that cross maps with response profiles and implementation draws.
    pilot : pathlib.Path, optional
        Completed pilot providing the stochastic reference for the integrated demo.

    Returns
    -------
    tuple
        Annual evaluations and the ordinary and crossed variance tables.
    """
    design = json.loads((folder / "design.json").read_text(encoding="utf-8"))
    plans = details.set_index(OPTION + ["inventory"], verify_integrity=True)
    records, variance, crossed = [], [], []
    identities = {}
    for case in cases:
        parameters = None
        root = pilot if pilot is not None and case == "stochastic" else folder
        _, manifest = load_completed_study(root / case)
        for strategy in strategies:
            name = strategy["name"]
            rule, limit, code = name.split("_")
            code = int(code)
            results = load_retained_stream_results(root / case / "runs" / name)
            if results.manifest_sha256 != manifest["runs"].get(f"runs/{name}/run_manifest.json"):
                raise ValueError("Fivemile run differs from the completed study")
            draws = scientific_draws(results, [] if case == "fixed" else design["landscape_seeds"],
                                     design["design"]["parameters"] if case in response_cases else 0)
            if parameters is None:
                parameters = draws
            elif draws != parameters:
                raise ValueError("Shared scientific parameters differ across Fivemile strategies")
            label = dict(case=case, rule=rule, limit=limit, cps=code)
            for i, inventory in results.inventories.items():
                booked = plans.loc[rule, limit, code, i]
                if [p["pid"] for p in inventory["placements"]] != booked.ordered_pids.split():
                    raise ValueError("Saved Fivemile units differ from the booked order")
            for record in results.records:
                i = record["realization_id"]
                digest = record["inventory_sha256"]
                if digest != identities.setdefault((name, i), digest):
                    raise ValueError("Physical inventory changed between Fivemile studies")
                plan = plans.loc[rule, limit, code, i]
                if record["total_cost_usd"] != plan.public_usd or record["bmp_count"] != plan["count"]:
                    raise ValueError("Retained Fivemile inventory differs from the priced plan")
                for pol in TARGETS:
                    pair = record["values"][pol + "_export"]["1"]
                    records.append(dict(**label, **draws[record["parameter_set_id"]],
                                        pollutant=pol, inventory=i, inventory_sha256=digest,
                                        run_manifest_sha256=results.manifest_sha256,
                                        parameter_set_id=record["parameter_set_id"],
                                        replicate_id=record["replicate_id"], evaluation_seed=record["evaluation_seed"],
                                        crop_ha=plan.crop_ha, public_usd=record["total_cost_usd"],
                                        baseline_kg_yr=pair["baseline"], scenario_kg_yr=pair["scenario"],
                                        avoided_kg_yr=-pair["change"]))
            for pol in TARGETS:
                # Variance is unchanged when converting change to avoided mass.
                change = results.summary["metrics"][pol + "_export"]["1"]["change"]
                parts = change["variance"]
                for key, value in parts["components"].items():
                    variance.append(dict(**label, pollutant=pol, component=key, variance=value,
                                         fraction=parts["fractions"][key]))
                if case != "fixed" and len(design["landscape_seeds"]) > 1:
                    split = change["crossed_factor_variance"]
                    for key, value in split["components"].items():
                        crossed.append(dict(**label, pollutant=pol, component=key, variance=value,
                                            levels=split["levels"], response_sets=split["response_sets"],
                                            fraction=split["fractions"][key],
                                            rms_within_factor_inventory_sd=split["rms_within_factor_inventory_sd"]))
    return pd.DataFrame(records), pd.DataFrame(variance), pd.DataFrame(crossed, columns=CROSSED_COLUMNS)


def summarize(folder, cases, strategies, details):
    """Export actual annual loads, signed reductions and framework variance shares.

    Parameters
    ----------
    folder : pathlib.Path
        Pilot directory containing one completed standard study per case.
    cases : sequence of str
        Names of the completed studies.
    strategies : list of dict
        Strategy entries shared by the main studies.
    details : pandas.DataFrame
        Booked enrollment decisions indexed by strategy and inventory ID.

    Returns
    -------
    pandas.DataFrame
        All main study evaluations for pairing with the sensitivity studies.
    """
    data, variance, crossed = read_cases(folder, cases, strategies, details)
    keys = ["case", "pollutant", *OPTION]
    summary = []
    for labels, group in data.groupby(keys):
        pol = labels[1]
        values = group.avoided_kg_yr
        summary.append(dict(zip(keys, labels), **_describe(values), inventories=group.inventory.nunique(),
                            landscapes=group.landscape_id.nunique(), responses=group.response_id.nunique(),
                            parameter_sets=group.parameter_set_id.nunique(), replicates=group.replicate_id.nunique(),
                            crop_ha=group.crop_ha.mean(), public_usd=group.public_usd.mean(),
                            attainment=(values >= TARGETS[pol]).mean(), increase=(values < 0).mean()))
    pd.DataFrame(_paired(data)).to_csv(folder / "paired.csv", index=False)
    pd.DataFrame(summary).to_csv(folder / "summary.csv", index=False)
    variance.to_csv(folder / "variance.csv", index=False)
    crossed.to_csv(folder / "crossed_variance.csv", index=False)
    data.to_csv(folder / "evaluations.csv", index=False)
    return data
