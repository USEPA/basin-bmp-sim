"""Estimate shared field-service charges and farm costs for retained plans."""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from hashlib import sha256
from math import fsum, isclose, isfinite, log, log1p, sqrt
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import pandas as pd
import yaml

from basin_bmp_sim.bmp_generation.strategy import BMPStrategy
from basin_bmp_sim.common.json_io import artifact_json_bytes
from basin_bmp_sim.config.strategy import resolve_strategy
from basin_bmp_sim.config.study import prepare_study
from basin_bmp_sim.outputs.retained_evaluations import load_retained_stream_results
from examples.east_fork.tools import ledgers as price_ledgers
from examples.east_fork.tools.decisions import verify as decisions_verify
from examples.east_fork.tools.enrollment import SELECTION
from examples.east_fork.tools.land import ACRE_HA
from examples.east_fork.tools.ledgers import _booking, account, read_bookings
from examples.east_fork.tools.rates import (
    DEFAULT_AREA_ACRES,
    DEFAULT_BUDGET_USD,
    DEFAULT_SCHEDULE,
    SOURCE,
    STATEWIDE,
    resolve_pricing,
)
from examples.east_fork.tools.records import PLAN, ROOT
from examples.east_fork.tools.verify import _digest, _files, check_inputs, verify_review

TEMPLATE = ROOT / "practices/farm_2026.json"

SERVICE_PATH = ROOT / "practices/service_rates.csv"

SURVEY_SERVICES = ("chisel", "drill_cover", "spray_self_propelled", "sample_grid", "variable_rate", "dry_fixed_rate")

TABLES = ["plans.csv", "fields.csv", "jobs.csv", "components.csv", "summary.csv"]

SERVICES = {329: ("chisel",), 340: ("drill_cover", "spray_self_propelled"), 590: ("variable_rate",)}


def load_farm(path=TEMPLATE):
    """Check nominal 2026 assumptions, keeping unknown costs distinct from explicit zeroes.

    Parameters
    ----------
    path : pathlib.Path
        Farm scenario using the keys in the supplied example.

    Returns
    -------
    dict
        Checked scenario for all three practices.
    """
    template = json.loads(TEMPLATE.read_text(encoding="utf-8"))
    farm = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(farm, dict) or farm.keys() != template.keys() or farm["price_year"] != 2026:
        raise ValueError("Expected the 2026 farm template and price year")
    for code in ("329", "340", "590"):
        row = farm[code]
        if not isinstance(row, dict) or row.keys() != template[code].keys():
            raise ValueError(f"Unexpected or missing inputs for {code}")
        for name, value in row.items():
            if value is None:
                continue
            signed = "_change_" in name or name == "margin_loss_usd_ac"
            if (type(value) not in (float, int) or not isfinite(value) or (not signed and value < 0)
                    or (name in ("benefiting_acres", "pure_live_lb_ac", "pure_live_fraction") and value == 0)
                    or (name == "pure_live_fraction" and value > 1)
                    or (name == "benefit_years" and (type(value) is not int or value < 1))):
                raise ValueError(f"Invalid {code} farm input {name}")
    n = farm["590"]
    if (n["old_pass_usd_ac"] is None) != (n["new_pass_usd_ac"] is None):
        raise ValueError("Supply both prices in a matched replacement quote")
    return farm


def _allocation(row, key):
    """Spread start-up expense over the acres and years that benefit from it.

    Parameters
    ----------
    row : dict
        Farm assumptions for the practice.
    key : str
        One-time expense in dollars.

    Returns
    -------
    float or None
        Dollars per acre-year, unknown if the allocation is incomplete.
    """
    if row[key] == 0:
        return 0.
    if None in (row[key], row["benefiting_acres"], row["benefit_years"]):
        return None
    return row[key] / row["benefiting_acres"] / row["benefit_years"]


def budgets(farm, rates):
    """Construct mutually exclusive annual operating scenarios in 2026 USD/ac.

    Parameters
    ----------
    farm : dict
        One checked set of farm assumptions.
    rates : dict
        Ohio service price summaries.

    Returns
    -------
    dict
        By practice and case, a dictionary of signed fixed items and another
        of signed service quantities. A missing fixed item blocks a complete total.
    """
    till, cover, nutrient = (farm[key] for key in ("329", "340", "590"))
    conversion = dict(conversion=_allocation(till, "conversion_usd"),
                      planting=till["planting_change_usd_ac"],
                      unshared_herbicide=till["unshared_herbicide_change_usd_ac"])
    owned = till["owned_chisel_avoidable_usd_ac"]
    no_till = {
        "no_pass_displaced": (conversion, {}),
        "hired_chisel_displaced": (conversion, {"chisel": -1}),
        "owned_chisel_displaced": (dict(conversion, avoided_owned_pass=None if owned is None else -owned), {}),
    }
    seed = None
    if None not in (cover["pure_live_lb_ac"], cover["pure_live_fraction"], cover["delivered_usd_lb"]):
        seed = cover["pure_live_lb_ac"] / cover["pure_live_fraction"] * cover["delivered_usd_lb"]
    rye = {
        "unchanged_spring": (dict(seed=seed, termination=0.), {"drill_cover": 1}),
        "changed_mix": (dict(seed=seed, product_change=cover["mix_change_usd_ac"]), {"drill_cover": 1}),
        "dedicated_spray": (dict(seed=seed, product=cover["dedicated_product_usd_ac"]),
                            {"drill_cover": 1, "spray_self_propelled": 1}),
    }
    delta, unit = nutrient["fertilizer_change_lb_ac"], nutrient["fertilizer_usd_lb"]
    fertilizer = None if None in (delta, unit) else delta * unit
    common = dict(initial_plan=_allocation(nutrient, "initial_plan_usd"), records=nutrient["records_usd_ac"],
                  fertilizer=0. if delta == 0 else fertilizer)
    # Survey marginals do not identify the variance of a paired price difference.
    if nutrient["old_pass_usd_ac"] is None:
        difference = rates["variable_rate"]["mean_usd_ac"] - rates["dry_fixed_rate"]["mean_usd_ac"]
        replacement = dict(survey_mean_difference=difference)
    else:
        replacement = dict(paired_difference=nutrient["new_pass_usd_ac"] - nutrient["old_pass_usd_ac"])
    event = rates["sample_grid"]["mean_usd_ac"]
    nutrients = {}
    for testing, cost in (("unchanged", 0.), ("3yr", event / 3), ("4yr", event / 4)):
        items = dict(common, incremental_testing=cost)
        nutrients[f"test_{testing}_same_pass"] = (dict(items, application=0.), {})
        nutrients[f"test_{testing}_replace"] = (dict(items, **replacement), {})
        nutrients[f"test_{testing}_additional"] = (items, {"variable_rate": 1})
    return {329: no_till, 340: rye, 590: nutrients}


def load_rates():
    """Match lognormal and gamma moments to each hired operation.

    Returns
    -------
    dict
        Survey summaries and distribution parameters by service. The observed
        minimum, median and maximum are checks on the fit, never truncation limits.
    """
    data = pd.read_csv(SERVICE_PATH)
    columns = ["year", "service", "n", "mean_usd_ac", "sd", "median", "min", "max", "page", "source"]
    if (set(data.columns) != set(columns) or set(data.service) != set(SURVEY_SERVICES)
            or data.service.duplicated().any() or data.isna().any().any()):
        raise ValueError("Expected exactly one complete Ohio survey row per service")
    rates = data.set_index("service").to_dict("index")
    for service, row in rates.items():
        m, d = row["mean_usd_ac"], row["sd"]
        if (row["year"] != 2026 or row["page"] not in (3, 4, 9) or not row["source"].startswith("https://")
                or not np.isfinite([m, d, row["n"], row["max"]]).all() or row["n"] < 2 or d <= 0
                or not 0 < row["min"] <= m <= row["max"] or not row["min"] <= row["median"] <= row["max"]):
            raise ValueError(f"Invalid Ohio custom service summary for {service}")
        variance_log = log1p((d / m) ** 2)
        row.update(mu_log=log(m) - variance_log / 2, sigma_log=sqrt(variance_log),
                   gamma_shape=(m / d) ** 2, gamma_scale=d ** 2 / m)
    return rates


def quotes(rates, service, family, seed, job_id, draws):
    """Reuse one service quote per job and draw regardless of field or evaluation order.

    Parameters
    ----------
    rates : dict
        Fitted survey rows from load_rates.
    service : str
        Hired operation. Different services have separate random streams.
    family : str
        Fixed arithmetic mean, lognormal or gamma.
    seed : int
        Nonnegative seed for the service experiment.
    job_id : str
        Stable identifier shared by fields covered by one quote.
    draws : int
        Number of alternative price realizations.

    Returns
    -------
    numpy.ndarray
        Per-acre service prices in draw order, before multiplying by area.
    """
    if service not in rates or family not in ("fixed", "lognormal", "gamma"):
        raise ValueError("Unknown service or price family")
    if type(seed) is not int or seed < 0 or type(draws) is not int or draws < 1:
        raise ValueError("Expected a nonnegative integer seed and positive integer draw count")
    if not isinstance(job_id, str) or not job_id.strip():
        raise ValueError("A service quote requires a job ID")
    row = rates[service]
    if family == "fixed":
        return np.full(draws, row["mean_usd_ac"], dtype=float)
    key = f"{seed}/{family}/{service}/{job_id}".encode()
    rng = np.random.default_rng(int.from_bytes(sha256(key).digest(), "big"))
    if family == "lognormal":
        return rng.lognormal(row["mu_log"], row["sigma_log"], draws)
    return rng.gamma(row["gamma_shape"], row["gamma_scale"], draws)


def _preview(pricing):
    """Generate the first county inventory under each distributed uniform strategy.

    Parameters
    ----------
    pricing : dict
        County rates for checking the framework's placement charges.

    Returns
    -------
    dict
        Verified bookings for the three matched and three budget alternatives.
    """
    bookings = {}
    for filename in ("study.yaml", "study_enrollment_1.yaml"):
        _, _, plan, _, _ = prepare_study(SOURCE / filename, SOURCE.parent / "preflight")
        for row in plan["strategies"]:
            rule, limit, code = row["name"].split("_")
            if rule != "uniform" or limit not in ("matched", "budget"):
                continue
            cfg = resolve_strategy(yaml.safe_load(row["inline_strategy"]), SOURCE)
            if cfg.get("budget_usd") != (DEFAULT_BUDGET_USD if limit == "budget" else None):
                raise ValueError("Unexpected county program budget")
            strategy = BMPStrategy(cfg)
            inv = strategy.generate(1, strategy.worker_seed(1))
            digest = sha256(artifact_json_bytes(inv)).hexdigest()
            rate = pricing["rates"][code]["public_usd_ha"]
            bookings[1, rule, limit, int(code), 1] = _booking(inv, int(code), rate, digest)
    return bookings


def _retained(source, pricing):
    """Read county investments from one scientific case of the completed price studies.

    Parameters
    ----------
    source : pathlib.Path
        Directory containing inputs, completed studies and their combined report.
    pricing : dict
        County prices checked against individual placements.

    Returns
    -------
    dict
        All county uniform bookings, once per independent block and inventory.
    """

    price_ledgers.verify(source)
    report = source / "report"
    ledger = pd.read_csv(report / "reenrollment.csv", dtype={"ordered_pids": str}, keep_default_na=False)
    county = ledger.loc[ledger.price_case.eq(DEFAULT_SCHEDULE) & ledger.rule.eq("uniform") & ledger.limit.ne("prior")]
    keys = [*PLAN, "run", "inventory_sha256"]
    annual = pd.read_csv(report / "annual.csv.gz", usecols=[*keys, "price_case", "case"])
    matched = annual.price_case.eq(DEFAULT_SCHEDULE) & annual.case.eq("susceptible")
    retained = annual.loc[matched, keys].drop_duplicates()
    plans = county.merge(retained, on=[*PLAN, "inventory_sha256"], how="left", validate="one_to_one")
    if plans.run.isna().any():
        raise ValueError("Missing county inventory in the annual results")
    bookings = {}
    for directory, rows in plans.groupby("run"):
        data = load_retained_stream_results(source / "runs" / directory)
        hashes = {r["realization_id"]: r["inventory_sha256"] for r in data.records}
        for row in rows.itertuples():
            inv = data.inventories[row.inventory]
            if (hashes[row.inventory] != row.inventory_sha256
                    or " ".join(p["pid"] for p in inv["placements"]) != row.ordered_pids
                    or inv["total_cost_usd"] != row.public_usd):
                raise ValueError("County ledger differs from the retained inventory")
            rate = pricing["rates"][str(row.cps)]["public_usd_ha"]
            key = row.block, row.rule, row.limit, row.cps, row.inventory
            bookings[key] = _booking(inv, row.cps, rate, row.inventory_sha256)
    return bookings


def _selection(source):
    """Freeze the six uniform programs before drawing service costs.

    Parameters
    ----------
    source : pathlib.Path or None
        Native price study, complete decision review or fresh preview.

    Returns
    -------
    tuple
        Plans, field areas, enrollment prices, provenance and optional source digest.
    """
    pricing = resolve_pricing()
    budget, limit = DEFAULT_BUDGET_USD, DEFAULT_AREA_ACRES
    marker = digest = None
    if source is None:
        origin = "generated"
        bookings = _preview(pricing)
    elif (source / "report/manifest.json").is_file():
        origin = "retained"
        marker = source / "report/manifest.json"
        digest = _digest(marker)
        bookings = _retained(source, pricing)
    else:
        marker = source / "manifest.json"
        digest = _digest(marker)
        decisions_verify(source)
        meta = json.loads(marker.read_bytes())
        if "summary_of" in meta:
            raise ValueError("A complete decision review with booked inventories is required")
        spec = meta["design"]
        pricing = resolve_pricing(spec.get("payment_schedule", STATEWIDE), spec.get("nutrient_scenario", 370))
        budget, limit = spec.get("public_budget_usd", budget), spec.get("area_limit_acres", limit)
        bookings = {}
        selectors = set()
        for block in range(1, meta["blocks"] + 1):
            folder = source / f"block_{block}"
            selectors.add(json.loads((folder / "design.json").read_bytes()).get("selector", "historical"))
            plans = pd.read_csv(folder / "plans.csv.gz", dtype={"ordered_pids": str}, keep_default_na=False)
            uniform = plans.query("rule == 'uniform' and limit != 'prior'")
            if not uniform.block.eq(block).all() or len(uniform) != 6 * spec["inventories"]:
                raise ValueError("Missing uniform programs in the decision review")
            bookings.update(read_bookings(folder, uniform, pricing))
        if selectors not in ({SELECTION}, {"historical"}):
            raise ValueError("Mixed or unknown field selection methods")
        origin = "decision_review" if SELECTION in selectors else "historical"
    if marker is not None and _digest(marker) != digest:
        raise ValueError("Source review changed during selection")
    settings = dict(pricing=pricing, budget_usd=budget, gross_factor=1.)
    ledger = account(bookings, bookings, pricing["payment_schedule"], settings, "reenroll", limit)
    columns = [*PLAN, "ordered_pids", "count", "crop_ha", "public_usd", "gross_usd", "acres",
               "budget_usd", "area_limit_acres", "inventory_sha256"]
    selected = ledger[columns].sort_values(PLAN, ignore_index=True)
    matched = selected.loc[selected.limit == "matched"]
    if (not selected.groupby(["block", "inventory"]).size().eq(6).all()
            or not matched.groupby(["block", "inventory"]).ordered_pids.nunique().eq(1).all()):
        raise ValueError("Incomplete uniform programs or mismatched land")
    fields = {(block, p["pid"], p["design"]["cost_quantity_ha"] / ACRE_HA)
              for (block, *_), (inv, _, _) in bookings.items() for p in inv["placements"]}
    return selected, pd.DataFrame(sorted(fields), columns=["block", "pid", "acres"]), pricing, origin, digest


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
    if fields.duplicated(["block", "pid"]).any():
        raise ValueError("One field has conflicting treated areas")
    area = fields.set_index(["block", "pid"]).acres.to_dict()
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
        pids = plan["ordered_pids"].split()
        if len(set(pids)) != len(pids) or any((plan["block"], pid) not in area for pid in pids):
            raise ValueError("Expected one mapped field per selected parcel")
        areas = {pid: area[plan["block"], pid] for pid in pids}
        acres = fsum(areas.values())
        if (len(areas) != plan["count"] or any(not np.isfinite(a) or a <= 0 for a in areas.values())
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
    pricing = resolve_pricing()
    if settings.get("origin") in ("historical", "decision_review"):
        recorded = settings["enrollment"]
        pricing = resolve_pricing(recorded["payment_schedule"], recorded["rates"]["590"]["scenario"])
    if (settings["format"] != 1 or settings["rates"] != load_rates()
            or settings["service_sha256"] != _digest(SERVICE_PATH, True)
            or settings["enrollment"] != pricing):
        raise ValueError("Changed service survey or enrollment schedule")
    load_farm(folder / "farm.json")


def run(output, *, source=None, farm_path=TEMPLATE, jobs=None, seed=901, draws=4096):
    """Publish reproducible partial budgets without changing the source study.

    Parameters
    ----------
    output : pathlib.Path
        Fresh result directory.
    source : pathlib.Path, optional
        Complete native price studies or a saved decision review.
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
    selected, fields, pricing, origin, digest = _selection(source)
    groups = assignments(selected, jobs)
    items, summary = compare(selected, fields, groups, farm, rates, seed, draws)
    mapping = [(g, s, p, j) for g, records in groups.items() for (s, p), j in sorted(records.items())]
    job_table = pd.DataFrame(mapping, columns=["grouping", "service", "pid", "job_id"])
    settings = dict(format=1, seed=seed, draws=draws, rates=rates, service_sha256=_digest(SERVICE_PATH, True),
                    source_manifest_sha256=digest, enrollment=pricing, origin=origin,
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
                        scripts={p.name: _digest(p, True) for p in sorted(Path(__file__).parent.glob("*.py"))})
        (stage / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        verify(stage)
        stage.rename(output)


def main():
    """Run a preview, reuse a decision review or verify an itemized cost experiment."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--from-review", type=Path, help="reuse a native price study or saved decision review")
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
