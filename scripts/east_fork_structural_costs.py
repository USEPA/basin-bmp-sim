"""Compare FY 2025 waterway and wetland designs on verified Fivemile installations."""

import argparse
from io import BytesIO, StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import pandas as pd

from basin_bmp_sim.outputs.inventories import inventory_source, read_inventory
from scripts.east_fork_capital import TEMPLATE, account, load_capital
from scripts.east_fork_contact import run_contact
from scripts.east_fork_landscape import ROOT
from scripts.east_fork_load_contact import run_load_contact
from scripts.east_fork_pilot_land import pilot_land
from scripts.east_fork_pilot_plans import Design
from scripts.east_fork_review import _digest, _files, check_inputs, verify_review
from scripts.east_fork_structure_prices import SCENARIOS, check_price, extend_price, prices
from scripts.east_fork_wetland import run as run_wetland


CANDIDATES = ROOT / "practices/wetland_candidates.csv"
PAIRS = ["site", "system_ha", "catchment_ha"]
EXPERIMENTS = {"waterway": 412, "load_contact": 412, "wetland": 656, "wetland/benchmark": 656}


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


def design_costs(root, rates, config):
    """Apply alternative schedules to the two single-site demonstration inventories.

    Parameters
    ----------
    root : pathlib.Path
        Structural review with the original generated inventories.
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
    for name in ("waterway", "wetland"):
        folder = root / name / "inputs"
        code = EXPERIMENTS[name]
        booked = json.loads((folder / "pricing.json").read_text(encoding="utf-8"))
        if booked != prices(code, booked["scenario"]):
            raise ValueError("Unexpected booked structural schedule")
        source = folder / "inventory"
        n, hashes, _ = inventory_source(source)
        inventory, digest = read_inventory(source, 1, hashes)
        placement, = inventory["placements"]
        if n != 1 or placement["cps"] != code or inventory["total_cost_usd"] != placement["cost_usd"]:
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
    required = ["settings.json", "design_costs.csv", "sites.csv", "candidate_costs.csv", "capital.json",
                "waterway/contact.csv", "load_contact/load_contact_routes.csv", "wetland/routes.csv",
                "wetland/outcomes.csv", "wetland/benchmark/outcomes.csv"]
    for name in EXPERIMENTS:
        required.extend(f"{name}/{file}" for file in ("inputs/pricing.json", "installation.csv",
                                                       "inputs/inventory/inventory_1.json"))
    settings = json.loads((folder / "settings.json").read_text(encoding="utf-8"))
    if settings["site_input"]:
        required.append("pool_input.csv")
    verify_review(folder, required)
    rates = _rates()
    if (settings["rates"] != {str(k): v for k, v in rates.items()}
            or settings["candidate_sha256"] != _digest(CANDIDATES, True)):
        raise ValueError("Changed candidate pairs or structural prices")
    for name, code in EXPERIMENTS.items():
        selected = json.loads((folder / name / "inputs/pricing.json").read_text(encoding="utf-8"))
        if selected != prices(code, settings["booked"][str(code)]):
            raise ValueError("The selected design differs from the saved inventory schedule")
    capital = load_capital(folder / "capital.json")
    mapping = folder / "pool_input.csv" if settings["site_input"] else None
    sites = candidates(mapping, settings["pool_fraction"])
    comparisons = {"design_costs.csv": design_costs(folder, rates, capital),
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


def run(output, *, design=Design(), waterway=2, wetland=2, capital=TEMPLATE, mapping=None, pool_fraction=None):
    """Run the packaged contact experiments and price the resulting physical designs.

    Parameters
    ----------
    output : pathlib.Path
        Fresh output directory.
    design : Design
        Common landscape count and random seed.
    waterway, wetland : int or None
        Selected schedule for each installation. None reproduces earlier pricing.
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
    for code, choice in ((412, waterway), (656, wetland)):
        prices(code, choice)
    rates = _rates()
    config = load_capital(capital)
    pool_input = Path(mapping).read_bytes() if mapping is not None else None
    sites = candidates(BytesIO(pool_input) if pool_input is not None else None, pool_fraction)
    settings = dict(rates=rates, booked={412: waterway, 656: wetland}, seed=design.seed,
                    landscape_seeds=design.landscape_seeds, pool_fraction=pool_fraction,
                    site_input=pool_input is not None,
                    candidate_source="https://doi.org/10.2489/jswc.2024.00077 (Table 3)",
                    candidate_sha256=_digest(CANDIDATES, True))
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as tmp:
        stage = Path(tmp) / "structures"
        stage.mkdir()
        if pool_input is not None:
            (stage / "pool_input.csv").write_bytes(pool_input)
        land = pilot_land()
        run_contact(stage / "waterway", land, design.landscape_seeds, scenario=waterway)
        run_load_contact(stage / "load_contact", land, design.landscape_seeds, scenario=waterway)
        run_wetland(stage / "wetland", design, scenario=wetland)
        design_costs(stage, rates, config).to_csv(stage / "design_costs.csv", index=False)
        sites.to_csv(stage / "sites.csv", index=False)
        candidate_prices(sites, rates[656]).to_csv(stage / "candidate_costs.csv", index=False)
        for name, data in (("settings", settings), ("capital", config)):
            (stage / f"{name}.json").write_text(json.dumps(data, indent=2, allow_nan=False) + "\n", encoding="utf-8")
        manifest = dict(inputs=inputs, results=_files(stage),
                        scripts={p.name: _digest(p, True) for p in sorted(Path(__file__).parent.glob("east_fork_*.py"))})
        (stage / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        verify(stage)
        stage.rename(output)


def main():
    """Build a review or check a completed one."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--landscapes", type=int)
    parser.add_argument("--seed", type=int)
    parser.add_argument("--waterway-scenario", type=int, choices=SCENARIOS[412])
    parser.add_argument("--wetland-scenario", type=int, choices=SCENARIOS[656])
    parser.add_argument("--legacy-costs", action="store_true")
    parser.add_argument("--capital", type=Path, help="FY 2025 capital assumptions in JSON")
    scope = parser.add_mutually_exclusive_group()
    scope.add_argument("--pools", type=Path, help="candidate table with per-site pool areas")
    scope.add_argument("--pool-fraction", type=float, help="assumed pool share of system area")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    if args.verify:
        changes = [v for k, v in vars(args).items() if k not in ("output", "verify", "legacy_costs")]
        if args.legacy_costs or any(v is not None for v in changes):
            parser.error("Verification cannot change the experiment")
        verify(args.output)
        print("Verified installed areas, prices and retained results.")
        return
    if args.legacy_costs and (args.waterway_scenario or args.wetland_scenario):
        parser.error("Choose legacy prices or FY 2025 scenarios")
    design = Design(seed=Design.seed if args.seed is None else args.seed,
                    landscapes=Design.landscapes if args.landscapes is None else args.landscapes)
    run(args.output, design=design, waterway=None if args.legacy_costs else args.waterway_scenario or 2,
        wetland=None if args.legacy_costs else args.wetland_scenario or 2, capital=args.capital or TEMPLATE,
        mapping=args.pools, pool_fraction=args.pool_fraction)
    print(f"Open {args.output / 'design_costs.csv'}")


if __name__ == "__main__":
    main()
