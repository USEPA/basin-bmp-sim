"""Test East Fork PLET runoff sensitivity to paired rainfall reconstructions."""

from contextlib import closing
from math import fsum, isclose
from pathlib import Path
import sqlite3

import numpy as np
import pandas as pd

from utils.download_wbd_huc12 import read_initial_plet_export


ROOT = Path(__file__).resolve().parents[1] / "examples/east_fork/plet_rusle"


def rain_pairs(annual, days, event):
    """Enumerate the existing rebuild grid against the workbook rain identity.

    Parameters
    ----------
    annual : float
        Annual precipitation in mm.
    days : float
        Rainy days per year.
    event : float
        Average runoff-producing event depth in mm.

    Returns
    -------
    list of tuple
        Compatible pairs of rain correction and runoff-day fraction.
    """
    if not all(np.isfinite(v) and v > 0 for v in (annual, days, event)):
        raise ValueError("Expected positive finite rainfall inputs")
    # Keep the 0.001 grid and relative event-depth tolerance of
    # utils.create_plet_model_inputs.reconstruct_rain_factors.
    pairs = [(r / 1000, d / 1000) for r in range(840, 901) for d in range(350, 501)
             if abs(annual * r / (days * d) - event) <= event * 1e-7]
    if not pairs:
        raise ValueError("No compatible rainfall pair on the reconstruction grid")
    return pairs


def climate_sensitivity(parameters, areas):
    """Compare paired reconstructions on whole hosts in their assigned HUCs.

    Parameters
    ----------
    parameters : list of dict
        Deterministic no-animal PLET load parameter diagnostic rows.
    areas : dict
        Hectares keyed by string parcel ID.

    Returns
    -------
    pandas.DataFrame
        One row per HUC and compatible factor pair. Event depth, curve
        numbers, category shares and infiltration fractions stay fixed.
    """
    book = read_initial_plet_export(ROOT / "reference/EastFork_plet_inputs.xlsx")
    with closing(sqlite3.connect((ROOT / "deterministic/parcels.gpkg").as_uri() + "?mode=ro", uri=True)) as db:
        ids = pd.read_sql_query("SELECT CAST(pid AS TEXT) AS pid, huc_id FROM parcel_huc", db)
    frame = pd.DataFrame(parameters).merge(ids, on="pid", validate="1:1")
    frame["ha"] = frame.pid.map(areas)
    if (len(frame) != len(ids) or len(frame) != len(parameters) or set(frame.pid) != set(areas)
            or not (np.isfinite(frame.ha) & (frame.ha > 0)).all()
            or set(frame.huc_id) != set(book.huc_id) or not book.huc_id.is_unique):
        raise ValueError("Incomplete host areas or assignments in rainfall sensitivity")

    rows = []
    for huc in book.itertuples(index=False):
        group = frame.loc[frame.huc_id == huc.huc_id]
        annual = huc.annual_precip_in * 25.4
        event = huc.avg_rain_in * 25.4
        pairs = rain_pairs(annual, huc.rain_days, event)
        fixed = (group.initial_rain_correction_fraction.iloc[0], group.initial_runoff_day_fraction.iloc[0])
        expected = {"annual_precip_in": huc.annual_precip_in, "event_rainfall_in": huc.avg_rain_in,
                    "rain_days": huc.rain_days, "rain_correction_fraction": fixed[0],
                    "runoff_day_fraction": fixed[1]}
        if fixed not in pairs or any(not np.allclose(group["initial_" + key], value, rtol=1e-10, atol=0)
                                     for key, value in expected.items()):
            raise ValueError(f"Scoped forcing disagrees with the workbook or grid for {huc.huc_id}")

        # Event runoff includes category weighting on urban parcels. An inch
        # over a hectare is 254 cubic metres. Only event frequency changes.
        area = fsum(group.ha)
        event_volume = 254 * fsum(group.ha * group.initial_event_runoff_in * group.initial_runoff_multiplier)
        recharge_volume = event * 10 * fsum(
            group.ha * group.initial_infiltration_fraction * group.initial_groundwater_multiplier)
        fixed_days = huc.rain_days * fixed[1]
        for volume, depth in [(event_volume, group.initial_annual_runoff_in),
                              (recharge_volume, group.initial_annual_infiltration_in)]:
            if not isclose(volume * fixed_days, 254 * fsum(group.ha * depth), rel_tol=1e-10, abs_tol=1e-7):
                raise ValueError(f"Annual water volume mismatch for {huc.huc_id}")
        for correction, fraction in pairs:
            days = huc.rain_days * fraction
            rows.append(dict(
                huc12=huc.huc_id, selected=(correction, fraction) == fixed, candidate_count=len(pairs),
                rain_correction_fraction=correction, runoff_day_fraction=fraction,
                precipitation_mm=annual, rainy_days=huc.rain_days, event_depth_mm=event, effective_days=days,
                identity_residual_mm=event * days - annual * correction,
                host_count=len(group), host_ha=area, runoff_m3_yr=event_volume * days,
                runoff_mm=event_volume * days / (10 * area), recharge_m3_yr=recharge_volume * days,
                recharge_mm=recharge_volume * days / (10 * area),
                runoff_change_m3_yr=event_volume * (days - fixed_days),
                recharge_change_m3_yr=recharge_volume * (days - fixed_days)))
    return pd.DataFrame(rows).sort_values(["huc12", "effective_days"]).reset_index(drop=True)
