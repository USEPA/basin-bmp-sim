"""Price hired services by job using nominal Ohio 2026 survey moments in USD/ac."""

from hashlib import sha256
from math import log, log1p, sqrt

import numpy as np
import pandas as pd

from scripts.east_fork_landscape import ROOT


SERVICE_PATH = ROOT / "practices/service_rates.csv"
SERVICES = ("chisel", "drill_cover", "spray_self_propelled", "sample_grid", "variable_rate", "dry_fixed_rate")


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
    if (set(data.columns) != set(columns) or set(data.service) != set(SERVICES)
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
