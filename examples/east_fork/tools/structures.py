"""Price measured waterway and wetland installations over their service lives."""

from __future__ import annotations

import argparse
import csv
import json
from hashlib import sha256
from io import BytesIO, StringIO
from math import exp, expm1, fsum, isclose, isfinite, log1p, ulp
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import pandas as pd

from basin_bmp_sim.common.money import cents_usd, placement_cents
from basin_bmp_sim.common.units import FT_TO_M
from basin_bmp_sim.common.validation import fields, finite, integer
from basin_bmp_sim.outputs.inventories import inventory_source, read_inventory
from basin_bmp_sim.outputs.retained_evaluations import load_retained_stream_results
from basin_bmp_sim.outputs.studies import load_completed_study
from examples.east_fork.tools.land import ACRE_HA, HA
from examples.east_fork.tools.rates import design_table
from examples.east_fork.tools.records import ROOT
from examples.east_fork.tools.verify import _digest, _files, check_inputs, verify_review

SCENARIOS = {412: (2, 5, 9, 10), 656: (12, 2, 1)}

QUANTITY = {412: "installed ac", 656: "pool ac"}

TEMPLATE = ROOT / "practices/capital_2025.json"

COMMON = ("mobilization_usd", "engineering_usd", "other_installation_usd")

UPFRONT = {
    412: (*COMMON, "drainage_usd", "blanket_usd", "inlets_usd", "outlets_usd", "water_control_usd"),
    656: (*COMMON, "dikes_usd", "control_structures_usd", "sediment_basins_usd"),
}

FUTURE = ("maintenance_usd_yr", "land_usd_yr", "repairs_usd_by_year", "salvage_usd")

TIME = ("horizon_years", "real_discount_rate")

CANDIDATES = ROOT / "practices/wetland_candidates.csv"

PAIRS = ["site", "system_ha", "catchment_ha"]

INSTALLATIONS = {"waterway": 412, "wetland": 656}

ARCHIVED = {**INSTALLATIONS, "load_contact": 412, "wetland/benchmark": 656}


def prices(cps, scenario):
    """Resolve one gross rate and both public tiers, or the archived component prices.

    Parameters
    ----------
    cps : int
        Grassed waterway (412) or constructed wetland (656).
    scenario : int or None
        FY 2025 Ohio design number. None selects the legacy fixed components.

    Returns
    -------
    dict
        Selected rates per hectare with their measured scope and source fingerprint.
    """
    if type(cps) is not int or cps not in SCENARIOS:
        raise ValueError("Only CPS 412 and 656 have structural prices")
    if scenario is None:
        source = "practices/legacy/deterministic.csv"
        raw = (ROOT / source).read_bytes().replace(b"\r\n", b"\n")
        rows = [r for r in csv.DictReader(StringIO(raw.decode())) if r["cps"] == str(cps)]
        amounts = {r["cost_component"]: float(r["value"]) for r in rows}
        if (len(amounts) != len(rows) or len(rows) != 2 or any(r["unit"] != "USD/ha" for r in rows)
                or any(not isfinite(v) or v <= 0 for v in amounts.values())):
            raise ValueError("Invalid legacy structural components")
        return dict(cps=cps, scenario=None, design="Legacy fixed components", quantity=QUANTITY[cps],
                    components_usd_ha=amounts, source=source, sha256=sha256(raw).hexdigest())
    if type(scenario) is not int or scenario not in SCENARIOS[cps]:
        raise ValueError(f"Unsupported Ohio scenario for CPS {cps}")
    source, raw, table = design_table()
    selected = table[(table.cps == cps) & (table.scenario == scenario)]
    if len(selected) != 1:
        raise ValueError(f"Missing Ohio scenario {scenario} for CPS {cps}")
    row = selected.iloc[0]
    fields = ("resource_usd_ac", "county_standard", "county_hu")
    gross, standard, hu = (float(row[k]) / ACRE_HA for k in fields)
    return dict(cps=cps, scenario=scenario, design=row.design, quantity=row.quantity,
                components_usd_ha={f"fy25_s45_scenario_{scenario}": gross},
                county_standard_usd_ha=standard, county_hu_usd_ha=hu, year=2025,
                s45_page=int(row.s45_page), brown_page=row.brown_page, clermont_page=row.clermont_page,
                source=source, sha256=sha256(raw).hexdigest())


def write_prices(folder, cps, scenario):
    """Stage only the chosen gross cost in the portable strategy's cost table.

    Parameters
    ----------
    folder : pathlib.Path
        Study inputs folder.
    cps : int
        Structural practice.
    scenario : int or None
        Selected Ohio design or historical reproduction.
    """
    selected = prices(cps, scenario)
    (folder / "pricing.json").write_text(json.dumps(selected, indent=2) + "\n", encoding="utf-8")
    name = "Grassed Waterway" if cps == 412 else "Constructed Wetland"
    with (folder / "bmp_cost.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(["cps", "cps_name", "cost_component", "unit", "value"])
        for component, rate in selected["components_usd_ha"].items():
            writer.writerow([cps, name, component, "USD/ha", rate])


def extend_price(selected, area_ha):
    """Apply each alternative payer rate once and round each installation to cents.

    Parameters
    ----------
    selected : dict
        One structural price selection.
    area_ha : float
        Measured top-bank area or treatment pool in hectares.

    Returns
    -------
    dict
        Gross cost and two alternative public payments on the same area.
    """
    if isinstance(area_ha, bool) or not isfinite(area_ha) or area_ha <= 0:
        raise ValueError("Expected a positive finite installation area")
    gross = placement_cents((rate, area_ha) for rate in selected["components_usd_ha"].values())
    row = dict(cps=selected["cps"], scenario=selected["scenario"], quantity_ha=area_ha,
               quantity_ac=area_ha / ACRE_HA, gross_usd=cents_usd(gross))
    for tier in ("county_standard_usd", "county_hu_usd"):
        rate = selected.get(tier + "_ha")
        row[tier] = None if rate is None else cents_usd(placement_cents([(rate, area_ha)]))
    return row


def waterway_area(length_m, width_m):
    """Measure the installed area for a 35 to 55 ft average top width.

    Parameters
    ----------
    length_m, width_m : float
        Channel length and average top width in metres.

    Returns
    -------
    float
        Installed hectares independent of the fraction of load treated.
    """
    # Allow the last bit of roundoff when a width was entered in metres.
    if (isinstance(length_m, bool) or not isfinite(length_m) or length_m <= 0
            or not 35 - 1e-12 <= width_m / FT_TO_M <= 55 + 1e-12):
        raise ValueError("Expected a positive length and a 35 to 55 ft waterway width")
    return length_m * width_m / HA


def check_price(placement, scenario):
    """Reconcile gross placement dollars with the independently measured footprint.

    Parameters
    ----------
    placement : dict
        Generated installation from the packaged strategy.
    scenario : int or None
        Selected cost case.

    Returns
    -------
    dict
        Audited amounts, counted just once per physical placement.
    """
    selected = prices(placement["cps"], scenario)
    design = placement["design"]
    meta = design["metadata"]
    if placement["cps"] == 412 and design["family"] == "grassed":
        area = waterway_area(meta["linear_length_m"], meta["width_m"])
        if not isclose(meta["buffer_area_ha"], area, rel_tol=1e-12):
            raise ValueError("Incorrect waterway footprint")
    elif placement["cps"] == 656 and design["family"] == "wetland":
        area = meta["wetland_area_ha"]
    else:
        raise ValueError("Structural practice and design disagree")
    if not isclose(design["cost_quantity_ha"], area, rel_tol=1e-12):
        raise ValueError("Installation area disagrees with cost quantity")
    row = extend_price(selected, area)
    if row["gross_usd"] != placement["cost_usd"]:
        raise ValueError("Booked cost differs from the selected structural design")
    return row


def _validate(config):
    """Require consistent timing, units and explicit provision for every component.

    Parameters
    ----------
    config : dict
        Per-installation amounts and common economic assumptions.
    """
    fields(config, ("price_year", *TIME, "412", "656"), (), "Capital assumptions")
    if config["price_year"] != 2025:
        raise ValueError("Use constant FY 2025 dollars")
    horizon = config["horizon_years"]
    if horizon is not None:
        integer(horizon, "horizon_years", low=1)
    if config["real_discount_rate"] is not None:
        finite(config["real_discount_rate"], "real_discount_rate", nonnegative=True)
    for code, upfront in UPFRONT.items():
        row = fields(config[str(code)], (*upfront, *FUTURE), (), f"CPS {code}")
        for name, amount in row.items():
            if amount is None:
                continue
            if name != "repairs_usd_by_year":
                finite(amount, name, nonnegative=True)
                continue
            if not isinstance(amount, dict):
                raise ValueError("Expected a repair schedule by year")
            for year, cost in amount.items():
                if not isinstance(year, str) or not year.isdecimal() or str(int(year)) != year:
                    raise ValueError("Use integer year labels for repairs")
                integer(int(year), "Repair year", low=1, high=horizon)
                finite(cost, "Repair cost", nonnegative=True)


def load_capital(path=TEMPLATE):
    """Read common timing and two practice profiles, retaining unknowns as nulls.

    Parameters
    ----------
    path : pathlib.Path
        JSON budget. Use explicit zeros for confirmed exclusions or amounts
        already included in the design and an empty object for no repairs.

    Returns
    -------
    dict
        Validated inputs suitable for saving with the run.
    """
    config = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    _validate(config)
    return config


def account(config, cps, gross_usd):
    """Calculate the cost of one installation before public transfers.

    Parameters
    ----------
    config : dict
        A common positive horizon and real rate expressed as a decimal.
        Assign shared mobilization once. Maintenance, land opportunity cost
        and dated repairs or replacements fall at year end. Salvage is a
        credit at the end of the final year.
    cps : int
        Waterway (412) or wetland (656).
    gross_usd : float
        Year-zero design benchmark for the installed channel or pool.

    Returns
    -------
    dict
        Priced installation subtotal, installation total if complete,
        annualized design alone, project present and equivalent annual
        costs when all inputs are known, and missing input names.
    """
    _validate(config)
    if type(cps) is not int or cps not in UPFRONT:
        raise ValueError("Capital accounting requires CPS 412 or 656")
    gross = finite(gross_usd, "Design cost", nonnegative=True)
    row = config[str(cps)]
    amounts = [gross, *(row[k] for k in UPFRONT[cps] if row[k] is not None)]
    known = cents_usd(placement_cents((v, 1.) for v in amounts))
    missing = [k for k in (*UPFRONT[cps], *FUTURE) if row[k] is None]
    missing.extend(k for k in TIME if config[k] is None)
    result = dict(known_installation_usd=known,
                  installation_usd=None if any(k in missing for k in UPFRONT[cps]) else known,
                  design_annual_usd=None, present_cost_usd=None, equivalent_annual_usd=None,
                  unpriced=" ".join(missing))
    years, rate = config["horizon_years"], config["real_discount_rate"]
    if years is None or rate is None:
        return result
    log_factor = log1p(rate)
    annuity = -expm1(-years * log_factor) / rate if rate else years
    result["design_annual_usd"] = gross / annuity
    if not missing:
        annual = row["maintenance_usd_yr"] + row["land_usd_yr"]
        repairs = fsum(v * exp(-int(y) * log_factor) for y, v in row["repairs_usd_by_year"].items())
        salvage = row["salvage_usd"] * exp(-years * log_factor)
        present = fsum((known, annual * annuity, repairs, -salvage))
        result.update(present_cost_usd=present, equivalent_annual_usd=present / annuity)
    return result


def candidates(mapping=None, pool_fraction=None):
    """Preserve the 12 system and drainage pairs in Nietch et al. (2024), Table 3.

    Parameters
    ----------
    mapping : pathlib.Path or file-like, optional
        Copy of the site table with some or all pool areas supplied.
    pool_fraction : float, optional
        Explicit common fraction of system area for a geometry sensitivity.

    Returns
    -------
    pandas.DataFrame
        Screened pairs, optional pool footprints and area ratios.
    """
    if mapping is not None and pool_fraction is not None:
        raise ValueError("Choose either a site mapping or a pool fraction")
    sites = pd.read_csv(CANDIDATES, keep_default_na=False, na_values=[""])
    if (list(sites) != [*PAIRS, "pool_ha"] or sites.site.tolist() != list(range(1, 13))
            or not np.isfinite(sites[PAIRS]).all().all() or (sites[PAIRS] <= 0).any().any()
            or sites.pool_ha.notna().any()):
        raise ValueError("Expected 12 unpriced system and catchment pairs")
    if mapping is not None:
        table = pd.read_csv(mapping, keep_default_na=False, na_values=[""], float_precision="round_trip")
        if list(table) != list(sites) or len(table) != len(sites):
            raise ValueError("Use the 12-row site template with its original column names")
        table = table.sort_values("site").reset_index(drop=True)
        if not table[PAIRS].eq(sites[PAIRS]).all().all():
            raise ValueError("Do not separate or change the published system and catchment pairs")
        sites["pool_ha"] = pd.to_numeric(table.pool_ha, errors="raise")
    if pool_fraction is not None:
        if isinstance(pool_fraction, bool) or not 0 < pool_fraction <= 1:
            raise ValueError("Expected a pool fraction in (0, 1]")
        sites["pool_ha"] = sites.system_ha * pool_fraction
    known = sites.pool_ha.notna()
    if (not np.isfinite(sites.pool_ha[known]).all() or (sites.pool_ha[known] <= 0).any()
            or (sites.pool_ha > sites.system_ha).any()
            or pd.api.types.is_bool_dtype(sites.pool_ha)):
        raise ValueError("Each known pool must be positive and within its system")
    sites["pool_basis"] = np.where(known, "assumed_fraction" if pool_fraction is not None else "site_input",
                                   "unknown")
    sites["catchment_per_system"] = sites.catchment_ha / sites.system_ha
    sites["catchment_per_pool"] = sites.catchment_ha / sites.pool_ha
    return sites


def candidate_prices(sites, rates):
    """Show three scoped wetland prices only where a pool area is available.

    Parameters
    ----------
    sites : pandas.DataFrame
        Checked pairs and pool areas.
    rates : list of dict
        FY 2025 wetland designs.

    Returns
    -------
    pandas.DataFrame
        Alternative prices by site. No catchment or system acreage is charged.
    """
    rows = []
    for site in sites.itertuples(index=False):
        for rate in rates:
            if pd.isna(site.pool_ha):
                result = dict(cps=656, scenario=rate["scenario"], quantity_ha=None, quantity_ac=None,
                              gross_usd=None, county_standard_usd=None, county_hu_usd=None)
            else:
                result = extend_price(rate, site.pool_ha)
            rows.append(dict(site=site.site, system_ha=site.system_ha, catchment_ha=site.catchment_ha,
                             pool_basis=site.pool_basis, design=rate["design"], **result))
    return pd.DataFrame(rows)


def _rates():
    """Return all seven distinct scopes from the shared price register.

    Returns
    -------
    dict
        Price cases by practice code.
    """
    return {code: [prices(code, case) for case in cases] for code, cases in SCENARIOS.items()}


def _installation(folder, name, rates):
    """Bind one installed footprint and its booked schedule to a verified study.

    Parameters
    ----------
    folder : pathlib.Path
        Completed native waterway or wetland study.
    name : str
        Expected strategy name.
    rates : list of dict
        FY 2025 alternatives for the selected practice.

    Returns
    -------
    dict
        Portable physical record and study, run and inventory identifiers.
    """
    fingerprint = _digest(folder / "study_manifest.json")
    plan, manifest = load_completed_study(folder)
    if [s["name"] for s in plan.get("strategies", [])] != [name]:
        raise ValueError(f"Expected a single {name} strategy")
    directory = plan["strategies"][0]["directory"]
    data = load_retained_stream_results(folder / directory)
    if (data.manifest_sha256 != manifest["runs"][f"{directory}/run_manifest.json"]
            or fingerprint != _digest(folder / "study_manifest.json")):
        raise ValueError("Structural study changed during verification")
    if data.inventory_ids != (1,) or not data.inventories or len(data.inventories[1]["placements"]) != 1:
        raise ValueError(f"Expected one retained {name} installation")
    code = INSTALLATIONS[name]
    practice, = data.strategy["practices"]
    components = practice["cost_components"]
    if any(c["unit"] != "usd/ha" or set(c["statistics"]) != {"value"} for c in components):
        raise ValueError("Expected deterministic gross prices per hectare")
    # CSV parsing can round the last binary digit. The placement charge
    # itself is checked independently to the exact cent in check_price.
    recorded = [c["statistics"]["value"] for c in components]
    matches = []
    for rate in [*rates, prices(code, None)]:
        expected = rate["components_usd_ha"].values()
        if len(recorded) == len(expected) and all(abs(x - y) <= 2 * ulp(y) for x, y in zip(recorded, expected)):
            matches.append(rate)
    if practice["cps"] != code or len(matches) != 1:
        raise ValueError("Expected an identifiable booked structural schedule")
    return dict(study_manifest_sha256=fingerprint, run_manifest_sha256=data.manifest_sha256,
                inventory_sha256=data.records[0]["inventory_sha256"], inventory=data.inventories[1],
                pricing=matches[0])


def design_costs(snapshots, rates, config):
    """Apply alternative schedules to the two single-site demonstration inventories.

    Parameters
    ----------
    snapshots : dict
        Verified records of the single channel and treatment pool.
    rates : dict
        Alternative prices for each practice.
    config : dict
        Common economic settings with separate one-job assumptions.

    Returns
    -------
    pandas.DataFrame
        One row per design on the original host. The multi-site contact
        experiment and hand-check benchmark are kept separate.
    """
    rows = []
    for name, code in INSTALLATIONS.items():
        record = snapshots[name]
        digest, inventory = record["inventory_sha256"], record["inventory"]
        booked = record["pricing"]
        if booked != prices(code, booked["scenario"]):
            raise ValueError("Unexpected booked structural schedule")
        placement, = inventory["placements"]
        if placement["cps"] != code or inventory["total_cost_usd"] != placement["cost_usd"]:
            raise ValueError("Expected one priced installation for each demonstration")
        footprint = check_price(placement, booked["scenario"])
        for case in rates[code]:
            values = extend_price(case, footprint["quantity_ha"])
            capital = account(config, code, values["gross_usd"])
            rows.append(dict(experiment=name, host_pid=placement["pid"], inventory_sha256=digest,
                             booked_scenario=booked["scenario"], booked_usd=placement["cost_usd"],
                             design=case["design"], quantity=case["quantity"], **values, **capital))
    return pd.DataFrame(rows)


def verify(folder):
    """Check inputs, retained model files and design accounting without new simulations.

    Parameters
    ----------
    folder : pathlib.Path
        Completed structural review.
    """
    folder = Path(folder)
    required = ["settings.json", "design_costs.csv", "sites.csv", "candidate_costs.csv", "capital.json"]
    settings = json.loads((folder / "settings.json").read_text(encoding="utf-8"))
    native = settings.get("format") == 2
    if native:
        required.append("installations.json")
    else:
        required.extend(["waterway/contact.csv", "load_contact/load_contact_routes.csv", "wetland/routes.csv",
                         "wetland/outcomes.csv", "wetland/benchmark/outcomes.csv"])
        for name in ARCHIVED:
            required.extend(f"{name}/{file}" for file in ("inputs/pricing.json", "installation.csv",
                                                          "inputs/inventory/inventory_1.json"))
    if settings["site_input"]:
        required.append("pool_input.csv")
    verify_review(folder, required)
    rates = _rates()
    if (settings["rates"] != {str(k): v for k, v in rates.items()}
            or settings["candidate_sha256"] != _digest(CANDIDATES, True)):
        raise ValueError("Changed candidate pairs or structural prices")
    if native:
        snapshots = json.loads((folder / "installations.json").read_bytes())
    else:
        snapshots = {}
        for name, code in ARCHIVED.items():
            source = folder / name / "inputs"
            booked = json.loads((source / "pricing.json").read_bytes())
            if booked != prices(code, settings["booked"][str(code)]):
                raise ValueError("The selected design differs from the saved inventory schedule")
            if name in INSTALLATIONS:
                n, hashes, _ = inventory_source(source / "inventory")
                if n != 1:
                    raise ValueError("Expected a single structural inventory")
                inventory, digest = read_inventory(source / "inventory", 1, hashes)
                snapshots[name] = dict(pricing=booked, inventory=inventory, inventory_sha256=digest)
    capital = load_capital(folder / "capital.json")
    mapping = folder / "pool_input.csv" if settings["site_input"] else None
    sites = candidates(mapping, settings["pool_fraction"])
    comparisons = {"design_costs.csv": design_costs(snapshots, rates, capital),
                   "sites.csv": sites, "candidate_costs.csv": candidate_prices(sites, rates[656])}
    for name, expected in comparisons.items():
        # Hash verification above is byte-exact. Recalculation permits small
        # platform differences in floating point output from discounting.
        reference = pd.read_csv(StringIO(expected.to_csv(index=False)))
        try:
            pd.testing.assert_frame_equal(pd.read_csv(folder / name), reference, check_dtype=False,
                                          rtol=1e-12, atol=1e-12)
        except AssertionError as exc:
            raise ValueError(f"Unexpected structural cost comparison in {name}") from exc


def run(output, *, waterway, wetland, capital=TEMPLATE, mapping=None, pool_fraction=None):
    """Price verified installations and pool assumptions without new annual evaluations.

    Parameters
    ----------
    output : pathlib.Path
        Fresh output directory.
    waterway, wetland : pathlib.Path
        Completed native single-site waterway and connected Fivemile wetland studies.
    capital : pathlib.Path
        Constant-dollar project assumptions.
    mapping : pathlib.Path, optional
        Published pairs with reconciled treatment pool areas.
    pool_fraction : float, optional
        Hypothetical pool fraction for all 12 candidates.
    """
    output = Path(output).resolve()
    if output.exists():
        raise FileExistsError(f"Choose a new directory, {output} exists")
    inputs = check_inputs()
    rates = _rates()
    snapshots = {}
    for name, folder in (("waterway", waterway), ("wetland", wetland)):
        if output.is_relative_to(Path(folder).resolve()):
            raise ValueError("Choose an output outside the completed studies")
        snapshots[name] = _installation(Path(folder), name, rates[INSTALLATIONS[name]])
    config = load_capital(capital)
    pool_input = Path(mapping).read_bytes() if mapping is not None else None
    sites = candidates(BytesIO(pool_input) if pool_input is not None else None, pool_fraction)
    settings = dict(format=2, rates=rates, pool_fraction=pool_fraction, site_input=pool_input is not None,
                    candidate_source="https://doi.org/10.2489/jswc.2024.00077 (Table 3)",
                    candidate_sha256=_digest(CANDIDATES, True))
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as tmp:
        stage = Path(tmp) / "structures"
        stage.mkdir()
        if pool_input is not None:
            (stage / "pool_input.csv").write_bytes(pool_input)
        design_costs(snapshots, rates, config).to_csv(stage / "design_costs.csv", index=False)
        sites.to_csv(stage / "sites.csv", index=False)
        candidate_prices(sites, rates[656]).to_csv(stage / "candidate_costs.csv", index=False)
        for name, data in (("settings", settings), ("capital", config), ("installations", snapshots)):
            (stage / f"{name}.json").write_text(json.dumps(data, indent=2, allow_nan=False) + "\n", encoding="utf-8")
        manifest = dict(inputs=inputs, results=_files(stage),
                        scripts={p.name: _digest(p, True) for p in sorted(Path(__file__).parent.glob("*.py"))})
        (stage / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        verify(stage)
        stage.rename(output)


def main():
    """Price two native studies or verify a completed structural review."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--waterway", type=Path, help="completed single-site waterway study")
    parser.add_argument("--wetland", type=Path, help="completed connected wetland study")
    parser.add_argument("--capital", type=Path, help="FY 2025 capital assumptions in JSON")
    scope = parser.add_mutually_exclusive_group()
    scope.add_argument("--pools", type=Path, help="candidate table with per-site pool areas")
    scope.add_argument("--pool-fraction", type=float, help="assumed pool share of system area")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    if args.verify:
        if any(v is not None for k, v in vars(args).items() if k not in ("output", "verify")):
            parser.error("Verification cannot change the experiment")
        verify(args.output)
        print("Verified installed areas, prices and retained results.")
        return
    if not args.waterway or not args.wetland:
        parser.error("Supply both --waterway and --wetland study directories")
    run(args.output, waterway=args.waterway, wetland=args.wetland, capital=args.capital or TEMPLATE,
        mapping=args.pools, pool_fraction=args.pool_fraction)
    print(f"Open {args.output / 'design_costs.csv'}")


if __name__ == "__main__":
    main()
