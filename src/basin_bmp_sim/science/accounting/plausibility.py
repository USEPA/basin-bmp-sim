"""Advisory screens for realized parcel loads and PLET water depths."""
from __future__ import annotations

from dataclasses import dataclass
from math import isclose, isfinite

import numpy as np

from basin_bmp_sim.common.quality import check
from basin_bmp_sim.common.validation import finite, list_value
from basin_bmp_sim.science.hydrology.plet_infiltration import _plet_corrected_annual_precip_in
from basin_bmp_sim.science.pollutants import normalize_pollutant_label


def validate_load_bounds(cfg, pollutants=None):
    """Parse optional empirical ranges for annual parcel loads before treatment.

    Parameters
    ----------
    cfg : dict
        Annual model configuration. Bounds are inclusive in kg/ha/yr.
    pollutants : sequence of str, optional
        Active pollutant labels from prepared inputs. When absent use any
        pollutant declaration in the model configuration.

    Returns
    -------
    dict
        Canonical pollutant labels mapped to finite lower and upper limits.
    """
    key = "load_bounds_kg_ha_yr"
    if key not in cfg:
        return {}
    entries = cfg[key]
    if not isinstance(entries, dict) or not entries:
        raise ValueError(f"{key} requires a nonempty mapping of pollutants to [minimum, maximum]")
    if pollutants is None:
        pollutants = cfg.get("pollutants")
    if isinstance(pollutants, str):
        pollutants = [pollutants]
    active = None if pollutants is None else {normalize_pollutant_label(pol) for pol in pollutants}
    bounds = {}
    for label, pair in entries.items():
        pol = normalize_pollutant_label(label)
        if pol in bounds or (active is not None and pol not in active):
            raise ValueError(f"{key} has a duplicate or inactive pollutant: {label}")
        if len(list_value(pair, key)) != 2:
            raise ValueError(f"{key}.{pol} requires [minimum, maximum]")
        low, high = (finite(v, f"{key}.{pol}", nonnegative=True) for v in pair)
        if low > high:
            raise ValueError(f"{key}.{pol} minimum exceeds maximum")
        bounds[pol] = (low, high)
    return bounds


@dataclass
class HydrologyScreen:
    """Accumulate exceedances from the original depth calculation in parcel order."""

    count: int = 0
    exceedances: int = 0
    excess: float = 0.
    worst: dict | None = None

    def observe(self, parameters, runoff, infiltration):
        """Compare empirical water terms to their common corrected precipitation.

        Parameters
        ----------
        parameters : mapping
            Realized PLET forcing used for this parcel.
        runoff, infiltration : float
            Annual depths in inches, including any multipliers.
        """
        rain = _plet_corrected_annual_precip_in(parameters)
        total = runoff + infiltration
        if not all(isfinite(v) and v >= 0 for v in (rain, runoff, infiltration, total)):
            raise ValueError(f"Invalid PLET water depth at parcel index {self.count}")
        if total > rain and not isclose(total, rain, rel_tol=1e-10, abs_tol=1e-10):
            self.exceedances += 1
            if total - rain > self.excess:
                self.excess = float(total - rain)
                self.worst = dict(index=self.count, rain_in=float(rain), runoff_in=float(runoff),
                                  infiltration_in=float(infiltration), excess_in=self.excess)
        self.count += 1


def check_plausibility(ctx, model, realization_id):
    """Report outlying baseline rates and hydrology without changing model state.

    Parameters
    ----------
    ctx : AnnualScientificContext
        Active parcel identities, pollutants and optional empirical bounds.
    model : AnnualModelRealization
        Initialized baseline including any animal sources before placement.
    realization_id : int
        Physical inventory identifier for tracing warnings.
    """
    ids = ctx.inputs.parcel_ids
    pollutants = ctx.inputs.pollutants
    bounds = validate_load_bounds(ctx.cfg, pollutants)
    missing = [p for p in pollutants if p not in bounds]
    if missing:
        check("annual.load_bounds.unchecked", "INFO", "No empirical load bounds supplied for these pollutants.",
              context={"pollutants": missing})
    for pol, (low, high) in bounds.items():
        rates = model.baseline_load_rates[:, pollutants.index(pol)]
        if not np.isfinite(rates).all():
            raise ValueError(f"Nonfinite baseline load rate for {pol}")
        below, above = rates < low, rates > high
        n = int(np.count_nonzero(below | above))
        detail = dict(realization_id=realization_id, parcels=len(ids), lower=low, upper=high,
                      below=int(below.sum()), above=int(above.sum()))
        if n:
            idx = int(np.maximum(low - rates, rates - high).argmax())
            detail.update(pid=str(ids[idx]), load_kg_ha_yr=float(rates[idx]))
        check(f"annual.load_bounds.{pol}", "WARNING" if n else "PASS",
              "Count of pre-treatment parcel rates outside the supplied range in kg/ha/yr.",
              value=n, unit="parcels", context=detail)
    if model.load_state is None:
        return
    screen = model.load_state.water_screen
    if screen is None or screen.count != len(ids):
        check("annual.hydrology", "INFO", "Water depths unavailable for a complete PLET screen.")
        return
    detail = dict(realization_id=realization_id, parcels=len(ids))
    if screen.worst:
        detail.update(screen.worst)
        detail["pid"] = str(ids[detail.pop("index")])
    check("annual.hydrology", "WARNING" if screen.exceedances else "PASS",
          "Count of parcels where runoff plus infiltration exceeds corrected precipitation.",
          value=screen.exceedances, unit="parcels", context=detail)
    check("annual.hydrology.max_excess", "INFO", "Largest positive annual excess water depth.",
          value=screen.excess, unit="in/yr", context=detail)
