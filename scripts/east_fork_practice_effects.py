"""Keep measured components separate from the modeled annual totals in East Fork."""

from math import fsum

import numpy as np
import pandas as pd

from basin_bmp_sim.common.io import read_config
from scripts.east_fork_landscape import ROOT
from scripts.east_fork_practice_study import run_response
from scripts.east_fork_source_transfer import STAT, control_rates
from scripts.east_fork_sources import _close


def nitrate_contrasts():
    """Compare published Illinois tile nitrate loads within each rotation phase.

    Returns
    -------
    pandas.DataFrame
        Annual contrasts in kg nitrate-N per hectare and fractions of the relevant baseline.
    """
    data = pd.read_csv(ROOT / "practices/tile_nitrate.csv").set_index("program")
    if not data.index.is_unique or not data.source_id.eq("S50").all():
        raise ValueError("Expected distinct fertilizer programs from S50")
    loads = data[["corn_kg_n_ha_yr", "soybean_kg_n_ha_yr"]].copy()
    if not np.isfinite(loads).all().all() or (loads <= 0).any().any():
        raise ValueError("Check the annual tile nitrate-N measurements")
    loads.columns = ["corn", "soybean"]
    loads["equal_area"] = loads.mean(axis=1)
    comparisons = [
        ("spring_rate_cut", "100S", "75S"),
        ("fall_to_split", "100F", "50S/50SD"),
        ("cover_given_split", "50S/50SD", "50S/50SD CC"),
        ("package", "100F", "50S/50SD CC"),
    ]
    rows = []
    for phase in loads:
        for name, before, after in comparisons:
            initial = loads.at[before, phase]
            final = loads.at[after, phase]
            rows.append(dict(contrast=name, phase=phase, reference=before, treatment=after,
                             reference_kg_n_ha_yr=initial, treatment_kg_n_ha_yr=final,
                             avoided_kg_n_ha_yr=initial - final, avoided_fraction=1 - final / initial))
    result = pd.DataFrame(rows)
    ratios = result.pivot(index="phase", columns="contrast", values="avoided_fraction")
    _close(1 - (1 - ratios.fall_to_split) * (1 - ratios.cover_given_split), ratios.package, "S50 package")
    return result


def no_till_fraction(dissolved):
    """Transfer two apparent component ratios from the Coshocton comparison.

    Parameters
    ----------
    dissolved : float
        Dissolved share of initial surface TP.

    Returns
    -------
    float
        Signed reduction relative to surface TP, conditional on the transferred ratios.
    """
    if not 0 <= dissolved <= 1:
        raise ValueError("Expected a fraction of surface phosphorus")
    # S34 means in kg P/ha/yr. Other P is total minus dissolved in each treatment.
    return dissolved * (1 - .32 / .21) + (1 - dissolved) * (1 - (.79 - .32) / (.84 - .21))


def component_inputs(areas, terms):
    """Expose only the mass matching each additional practice mechanism.

    Parameters
    ----------
    areas : pandas.DataFrame
        Mapped crop and likely tile overlap per parent parcel.
    terms : pandas.DataFrame
        Per-hectare rates and efficiencies from the paired experiments.

    Returns
    -------
    list of tuple
        Code, contrast, signed surface and shallow TP efficiencies, recent
        share of tile-proxy TP susceptible to treatment and source.
    """
    crop = areas.crop_ha.sum()
    if (not np.isfinite(areas[["crop_ha", "tile_crop_ha"]]).all().all()
            or (areas.crop_ha <= 0).any() or (areas.tile_crop_ha < 0).any()
            or (areas.tile_crop_ha > areas.crop_ha + 1e-8).any() or crop <= 0):
        raise ValueError("Expected a positive crop area and nested tile area")
    cases = terms.set_index(["response", "cps", "pollutant", "pathway"]).efficiency
    high_till = cases.at[("plet_surface", "340", "TP", "surface")]
    generic = cases.at[("control", "590", "TP", "shallow subsurface")]
    bounds = pd.read_csv(STAT.parent / "stochastic/bmp_efficiency.csv").set_index(["cps", "pollutant", "pathway"])
    adverse = bounds.at[(340, "TP", "shallow subsurface"), "min"]
    if not np.isfinite(adverse) or adverse >= 0:
        raise ValueError("Expected a negative cover crop TP sensitivity")
    # S21 reports 5% of annual *tile TP* from recent applications. Test complete
    # interception of that component as a limit, leaving legacy losses untouched.
    return [
        (590, "shallow_control_on_tile", 0., generic, 1., "control"),
        (590, "all_recent_tile_p_avoided", 0., 1., .05, "S21"),
        (340, "high_till_only", high_till, 0., 1., "S18"),
        (340, "high_till_and_tile_increase", high_till, adverse, 1., "S18 + control minimum (S19 sign)"),
        (340, "tile_increase_only", 0., adverse, 1., "control minimum (S19 sign)"),
        (340, "high_till_unverified", 0., 0., 1., "S18"),
        (329, "study_mix", no_till_fraction(.21 / .84), 0., 1., "S34"),
        (329, "equal_p_forms", no_till_fraction(.5), 0., 1., "S34"),
    ]


def phosphorus(folder, areas, terms, inventories):
    """Run the eight TP sensitivities and read their signed annual endpoints.

    Parameters
    ----------
    folder : pathlib.Path
        Portable crop-study inputs.
    areas : pandas.DataFrame
        Cropped area and likely tile overlap indexed by parcel ID.
    terms : pandas.DataFrame
        Verified pathway rates and efficiencies from the comparison studies.
    inventories : dict
        Ten-unit plans against which each sensitivity is checked.

    Returns
    -------
    pandas.DataFrame
        Outlet response, eligible supply and removal by pathway for each case.
    """
    rows = []
    study = read_config(folder / "study_control.yaml")
    rates = control_rates()
    crop, tile = areas.crop_ha.sum(), areas.tile_crop_ha.sum()
    for code, label, surface, shallow, share, basis in component_inputs(areas, terms):
        case = "tp_" + label
        selected = [s for s in study["strategies"] if s["name"] == f"cps_{code}"]
        table = pd.read_csv(folder / "efficiency_control.csv")
        table["value"] = 0.
        target = (table.cps == code) & (table.pollutant == "TP")
        table.loc[target & (table.pathway == "surface"), "value"] = surface
        table.loc[target & (table.pathway == "shallow subsurface"), "value"] = shallow
        exposure = [dict(cps=code, pollutant="TP", pathway="surface", fraction=1.,
                         efficiency_basis="conditional_on_susceptible_mass")]
        for pid, field in areas.iterrows():
            fraction = min(1., field.tile_crop_ha / field.crop_ha) * share
            exposure.append(dict(cps=code, pollutant="TP", pathway="shallow subsurface", source_pid=pid,
                                 fraction=float(fraction), efficiency_basis="conditional_on_susceptible_mass"))
        (name, data), = run_response(folder, case, dict(study, strategies=selected), table, exposure=exposure)
        record, = data.records
        if data.inventories[record["realization_id"]] != inventories[str(code)]:
            raise ValueError("A TP sensitivity changed the control plan")
        impacts = record["diagnostics"]["tables"]["bmp_exposure"]
        top = [r for r in impacts if r["pathway"] == "surface"]
        sub = [r for r in impacts if r["pathway"] == "shallow subsurface"]
        supplied = fsum(r["design_kg_yr"] for r in top)
        exposed = fsum(r["exposed_kg_yr"] for r in sub)
        removed = fsum(r["removed_kg_yr"] for r in top)
        tile_removed = fsum(r["removed_kg_yr"] for r in sub)
        avoided = -record["values"]["TP_export"]["1"]["change"]
        _close([supplied, exposed, removed, tile_removed, avoided],
               [crop * rates.at["TP", "surface"], tile * rates.at["TP", "shallow subsurface"] * share,
                supplied * surface, exposed * shallow, removed + tile_removed], label)
        rows.append(dict(cps=str(code), contrast=label, surface_avoided_kg_yr=removed, tile_avoided_kg_yr=tile_removed,
                         basis=basis, avoided_tp_kg_yr=avoided, crop_ha=crop, tile_crop_ha=tile,
                         surface_tp_kg_yr=supplied, tile_exposed_tp_kg_yr=exposed, run=f"studies/{case}/runs/{name}"))
    result = pd.DataFrame(rows)
    reference = result.contrast == "shallow_control_on_tile"
    result["tile_proxy_tp_kg_yr"] = result.loc[reference, "tile_exposed_tp_kg_yr"].item()
    return result
