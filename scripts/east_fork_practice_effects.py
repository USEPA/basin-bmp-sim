"""Keep measured components separate from the modeled annual totals in East Fork."""

import numpy as np
import pandas as pd

from scripts.east_fork_landscape import ROOT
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


def component_checks(areas, terms):
    """Expose only the mass matching each additional practice mechanism.

    Parameters
    ----------
    areas : pandas.DataFrame
        Mapped crop and likely tile overlap per parent parcel.
    terms : pandas.DataFrame
        Per-hectare rates and efficiencies from the paired experiments.

    Returns
    -------
    pandas.DataFrame
        Signed component changes and the balances they affect. Rows are alternatives.
    """
    crop = areas.crop_ha.sum()
    tile = areas.tile_crop_ha.sum()
    if (not np.isfinite(areas[["crop_ha", "tile_crop_ha"]]).all().all()
            or (areas.crop_ha <= 0).any() or (areas.tile_crop_ha < 0).any()
            or (areas.tile_crop_ha > areas.crop_ha + 1e-8).any() or crop <= 0):
        raise ValueError("Expected a positive crop area and nested tile area")
    rates = control_rates()
    surface = crop * rates.at["TP", "surface"]
    shallow = tile * rates.at["TP", "shallow subsurface"]
    cases = terms.set_index(["response", "cps", "pollutant", "pathway"]).efficiency
    high_till = cases.at[("plet_surface", "340", "TP", "surface")]
    generic = cases.at[("control", "590", "TP", "shallow subsurface")]
    bounds = pd.read_csv(STAT.parent / "stochastic/bmp_efficiency.csv").set_index(["cps", "pollutant", "pathway"])
    adverse = bounds.at[(340, "TP", "shallow subsurface"), "min"]
    if not np.isfinite(adverse) or adverse >= 0:
        raise ValueError("Expected a negative cover crop TP sensitivity")
    # S21 reports 5% of annual *tile TP* from recent applications. Test complete
    # interception of that component as a limit, leaving legacy losses untouched.
    rows = [("590", "shallow_control_on_tile", 0., shallow * generic, "control"),
            ("590", "all_recent_tile_p_avoided", 0., shallow * .05, "S21"),
            ("340", "high_till_only", surface * high_till, 0., "S18"),
            ("340", "high_till_and_tile_increase", surface * high_till, shallow * adverse, "S18 + control minimum (S19 sign)"),
            ("340", "tile_increase_only", 0., shallow * adverse, "control minimum (S19 sign)"),
            ("340", "high_till_unverified", 0., 0., "S18")]
    for name, share in (("study_mix", .21 / .84), ("equal_p_forms", .5)):
        rows.append(("329", name, surface * no_till_fraction(share), 0., "S34"))
    table = pd.DataFrame(rows, columns=["cps", "contrast", "surface_avoided_kg_yr", "tile_avoided_kg_yr", "basis"])
    table["avoided_tp_kg_yr"] = table.surface_avoided_kg_yr + table.tile_avoided_kg_yr
    table["crop_ha"] = crop
    table["tile_crop_ha"] = tile
    table["surface_tp_kg_yr"] = surface
    table["tile_proxy_tp_kg_yr"] = shallow
    return table
