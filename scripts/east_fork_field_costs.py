"""Compare 2026 hired-service quotes on the same Fivemile county-standard fields."""

import argparse
from collections import defaultdict
import json
from math import fsum, isclose, sqrt
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import pandas as pd

from scripts.east_fork_cost_accounting import PLAN
from scripts.east_fork_cost_comparison import _cohort, _reference
from scripts.east_fork_decision_inputs import saved_block_design
from scripts.east_fork_field_budget import TEMPLATE, budgets, load_farm
from scripts.east_fork_landscape import ACRE_HA
from scripts.east_fork_pilot_land import pilot_land
from scripts.east_fork_pilot_plans import Design, candidate_table, plans
from scripts.east_fork_practice_costs import resolve_pricing
from scripts.east_fork_review import _digest, _files, check_inputs, verify_review
from scripts.east_fork_service_quotes import SERVICE_PATH, load_rates, quotes


TABLES = ["plans.csv", "fields.csv", "jobs.csv", "components.csv", "summary.csv"]
SERVICES = {329: ("chisel",), 340: ("drill_cover", "spray_self_propelled"), 590: ("variable_rate",)}


def _selection(source):
    """Replay the six uniform programs at county prices before drawing any service costs.

    Parameters
    ----------
    source : pathlib.Path or None
        Verified decision review, or use the first preview queue.

    Returns
    -------
    tuple
        County selections and their selected field acres by block and parcel.
    """
    if source is None:
        meta = {"blocks": 1}
        design = Design(seed=12701, inventories=1)
    else:
        meta, design, annual = _reference(source)
    selected, areas = [], []
    for block in range(1, meta["blocks"] + 1):
        if source is None:
            spec, land, offers = design, pilot_land(), None
        else:
            spec = saved_block_design(design, block, meta)
            land, offers, _, _, _ = _cohort(source / f"block_{block}", spec, block, annual.loc[annual.block == block])
        fields, cap = candidate_table(land, public_budget_usd=spec.public_budget_usd)
        details, _, _ = plans(spec, 1, fields, cap, offers=offers)
        keep = details.rule.eq("uniform") & details.limit.isin(["matched", "budget"])
        subset = details.loc[keep, [*PLAN, "ordered_pids", "count", "crop_ha", "public_usd", "gross_usd"]].copy()
        subset["block"] = block
        subset["acres"] = subset.crop_ha / ACRE_HA
        subset["budget_usd"] = np.where(subset.limit.eq("budget"), spec.public_budget_usd, np.nan)
        subset["area_limit_acres"] = np.where(subset.limit.eq("matched"), spec.area_limit_acres, np.nan)
        selected.append(subset)
        used = {pid for order in subset.ordered_pids for pid in order.split()}
        areas.extend(dict(block=block, pid=str(r.pid), acres=r.crop_ha / ACRE_HA)
                     for r in fields.itertuples() if str(r.pid) in used)
    return pd.concat(selected, ignore_index=True), pd.DataFrame(areas, columns=["block", "pid", "acres"])


def assignments(selected, path=None):
    """Define jobs independently of response draws, eligibility rules and pollutants.

    Parameters
    ----------
    selected : pandas.DataFrame
        Whole-field plans with ordered parcel IDs.
    path : pathlib.Path, optional
        Complete service, pid and job_id assignments for this experiment.

    Returns
    -------
    dict
        (Service, parcel) to job ID for each dependence case.
    """
    keys = sorted({(s, pid) for r in selected.itertuples() for pid in r.ordered_pids.split() for s in SERVICES[r.cps]})
    if path is None:
        return {"independent": {key: key[1] for key in keys}, "shared": {key: "all" for key in keys}}
    data = pd.read_csv(path, dtype=str, keep_default_na=False)
    if (list(data) != ["service", "pid", "job_id"] or data.duplicated(["service", "pid"]).any()
            or any(not x.strip() or x != x.strip() for x in data.job_id)):
        raise ValueError("Expected unique service and pid pairs with nonempty job IDs")
    observed = data.set_index(["service", "pid"]).job_id.to_dict()
    if set(keys) != observed.keys():
        raise ValueError("Supply exactly the jobs for the selected services and fields")
    return {"assigned": observed}


def _service_totals(areas, mapping, services, rates, family, seed, draws):
    """Combine job acreage before multiplying by a shared service price.

    Parameters
    ----------
    areas : dict
        Selected acres by parcel ID.
    mapping : dict
        Job IDs by service and parcel.
    services : tuple
        Hired operations for this practice.
    rates : dict
        Survey means and fitted parameters.
    family : str
        Price distribution.
    seed, draws : int
        Price stream and number of conditional quotes.

    Returns
    -------
    dict
        Vector of modeled expenses and exact variance per service.
    """
    result = {}
    for service in services:
        jobs = defaultdict(float)
        for pid in sorted(areas):
            jobs[mapping[service, pid]] += areas[pid]
        amount = np.zeros(draws)
        for job, acres in sorted(jobs.items()):
            amount += acres * quotes(rates, service, family, seed, job, draws)
        variance = 0. if family == "fixed" else rates[service]["sd"] ** 2 * fsum(a * a for a in jobs.values())
        result[service] = amount, variance
    return result


def _summary(items, services, rates, totals, acres, draws, loss, payment):
    """Keep partial operating expenses, a complete operating change and net cost distinct.

    Parameters
    ----------
    items, services : dict
        Fixed component rates and signed counts of hired passes.
    rates, totals : dict
        Survey moments per acre and simulated service totals for these fields.
    acres : float
        Total participating area for this alternative.
    draws : int
        Quote realizations, one for fixed prices.
    loss, payment : float or None
        Additional annual lost margin and transfer per acre for the same price year.

    Returns
    -------
    dict
        Analytical and simulated summaries on the same plan and price basis.
    """
    missing = [k for k, v in items.items() if v is None]
    fixed = acres * fsum(v for v in items.values() if v is not None)
    expected = fixed + acres * fsum(s * rates[k]["mean_usd_ac"] for k, s in services.items())
    values = np.full(draws, fixed)
    for service, sign in services.items():
        values += sign * totals[service][0]
    exact_sd = sqrt(fsum(s * s * totals[k][1] for k, s in services.items()))
    if acres and not services and len(missing) == len(items):
        # For example, the absence of an owned-machinery estimate is not a free pass.
        expected = exact_sd = np.nan
        values.fill(np.nan)
    q05, q50, q95 = np.quantile(values, [.05, .50, .95])
    mean = values.mean()
    operating = mean if not missing or not acres else None
    net = None
    if None not in (operating, loss, payment):
        net = operating + acres * (loss - payment)
    return dict(unpriced=" ".join(missing), expected_subtotal_usd=expected, expected_sd_usd=exact_sd,
                mean_subtotal_usd=mean, sd_usd=values.std(ddof=1) if exact_sd > 0 else exact_sd,
                p05_usd=q05, p50_usd=q50, p95_usd=q95, mean_operating_change_usd=operating,
                mean_net_farm_usd=net, expected_subtotal_usd_ac=expected / acres if acres else None,
                expected_sd_usd_ac=exact_sd / acres if acres else None,
                p05_usd_ac=q05 / acres if acres else None, p95_usd_ac=q95 / acres if acres else None)


def compare(selected, fields, groups, farm, rates, seed, draws):
    """Price each selected plan without rebooking or applying a signed farm cost to placement.

    Parameters
    ----------
    selected, fields : pandas.DataFrame
        Plans and contributing field areas.
    groups : dict
        Job assignments for the chosen dependence scenarios.
    farm, rates : dict
        Itemized annual farm inputs and survey summaries.
    seed, draws : int
        Service seed and number of price realizations per stochastic family.

    Returns
    -------
    tuple
        Itemized expectations and conditional distributions for each physical plan.
    """
    if type(seed) is not int or seed < 0 or type(draws) is not int or draws < 2:
        raise ValueError("Use a nonnegative service seed and at least two draws")
    cases = budgets(farm, rates)
    area = fields.set_index(["block", "pid"], verify_integrity=True).acres.to_dict()
    components, rows = [], []
    for code, alternatives in cases.items():
        for case, (items, services) in alternatives.items():
            for name, value in items.items():
                components.append(dict(cps=code, case=case, component=name, basis="fixed", expected_usd_ac=value))
            for name, sign in services.items():
                components.append(dict(cps=code, case=case, component=name, basis="job",
                                       expected_usd_ac=sign * rates[name]["mean_usd_ac"]))
    for plan in selected.to_dict("records"):
        code = plan["cps"]
        key = {k: plan[k] for k in PLAN}
        areas = {pid: area[plan["block"], pid] for pid in plan["ordered_pids"].split()}
        acres = fsum(areas.values())
        if (len(areas) != plan["count"] or any(a <= 0 for a in areas.values())
                or not isclose(acres, plan["acres"], abs_tol=1e-9)):
            raise ValueError("Selected field acreage differs from the plan")
        loss, payment = (farm[str(code)][k] for k in ("margin_loss_usd_ac", "payment_usd_ac"))
        for grouping, mapping in groups.items():
            for family in ("fixed", "lognormal", "gamma"):
                n = 1 if family == "fixed" else draws
                totals = _service_totals(areas, mapping, SERVICES[code], rates, family, seed, n)
                for case, (items, services) in cases[code].items():
                    stats = _summary(items, services, rates, totals, acres, n, loss, payment)
                    rows.append(dict(**key, case=case, grouping=grouping, family=family, draws=n,
                                     acres=acres, **stats))
    return pd.DataFrame(components), pd.DataFrame(rows)


def verify(folder):
    """Check the recorded field-cost inputs and all retained tables.

    Parameters
    ----------
    folder : pathlib.Path
        Completed itemized experiment.
    """
    folder = Path(folder)
    verify_review(folder, [*TABLES, "farm.json", "settings.json"])
    settings = json.loads((folder / "settings.json").read_text(encoding="utf-8"))
    if (settings["format"] != 1 or settings["rates"] != load_rates()
            or settings["service_sha256"] != _digest(SERVICE_PATH, True)
            or settings["enrollment"] != resolve_pricing()):
        raise ValueError("Changed service survey or county enrollment schedule")
    load_farm(folder / "farm.json")


def run(output, *, source=None, farm_path=TEMPLATE, jobs=None, seed=901, draws=4096):
    """Publish reproducible partial budgets without changing the source study.

    Parameters
    ----------
    output : pathlib.Path
        Fresh result directory.
    source : pathlib.Path, optional
        Decision review with the original offers.
    farm_path : pathlib.Path
        Nominal 2026 farm scenario.
    jobs : pathlib.Path, optional
        User-supplied job grouping by service and field.
    seed, draws : int
        Service price stream and number of draws per stochastic family.
    """
    output = Path(output).resolve()
    if output.exists():
        raise FileExistsError(f"Choose a new directory, {output} exists")
    if source is not None:
        source = Path(source).resolve()
        if output.is_relative_to(source):
            raise ValueError("Choose a directory outside the source review")
    inputs = check_inputs()
    rates, farm = load_rates(), load_farm(farm_path)
    digest = None if source is None else _digest(source / "manifest.json")
    selected, fields = _selection(source)
    if source is not None and _digest(source / "manifest.json") != digest:
        raise ValueError("Source review changed during selection")
    groups = assignments(selected, jobs)
    items, summary = compare(selected, fields, groups, farm, rates, seed, draws)
    mapping = [(g, s, p, j) for g, records in groups.items() for (s, p), j in sorted(records.items())]
    job_table = pd.DataFrame(mapping, columns=["grouping", "service", "pid", "job_id"])
    settings = dict(format=1, seed=seed, draws=draws, rates=rates, service_sha256=_digest(SERVICE_PATH, True),
                    source_manifest_sha256=digest, enrollment=resolve_pricing(),
                    grouping=list(groups), numpy_version=np.__version__)
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as tmp:
        stage = Path(tmp) / "field_costs"
        stage.mkdir()
        for name, table in zip(TABLES, (selected, fields, job_table, items, summary), strict=True):
            table.to_csv(stage / name, index=False)
        for name, data in (("settings.json", settings), ("farm.json", farm)):
            (stage / name).write_text(json.dumps(data, indent=2, allow_nan=False) + "\n", encoding="utf-8")
        manifest = dict(inputs=inputs, results=_files(stage),
                        scripts={p.name: _digest(p, True) for p in sorted(Path(__file__).parent.glob("east_fork_*.py"))})
        (stage / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        verify(stage)
        stage.rename(output)


def main():
    """Run a preview, reuse a decision review or verify an itemized cost experiment."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--from-review", type=Path, help="reuse a complete Fivemile decision review")
    parser.add_argument("--farm", type=Path, help="farm assumptions in the farm_2026.json format")
    parser.add_argument("--jobs", type=Path, help="CSV with service,pid,job_id for the selected fields")
    parser.add_argument("--seed", type=int, help="seed for quotes only (default 901)")
    parser.add_argument("--draws", type=int, help="draws for each stochastic family (default 4096)")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    if args.verify:
        if any(x is not None for x in (args.from_review, args.farm, args.jobs, args.seed, args.draws)):
            parser.error("Verification cannot change the experiment")
        verify(args.output)
        print("Verified field cost inputs and results.")
    else:
        run(args.output, source=args.from_review, farm_path=args.farm or TEMPLATE, jobs=args.jobs,
            seed=901 if args.seed is None else args.seed, draws=4096 if args.draws is None else args.draws)
        print(f"Open {args.output / 'summary.csv'}")


if __name__ == "__main__":
    main()
