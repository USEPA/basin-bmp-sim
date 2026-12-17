"""Score external cost predictions on whole farms, years or projects held out of calibration."""

import csv
from math import fsum, isfinite
from pathlib import Path

import pandas as pd


STRATA = ["holdout_unit", "cps", "price_year", "evidence", "cost_basis", "scope"]
INTERVAL = ["nominal_coverage", "lower_usd", "upper_usd"]
COLUMNS = ["evaluation_id", "holdout_unit", "holdout_id", "held_out", *STRATA[1:],
           "predicted_usd", "observed_usd", *INTERVAL]
SUMMARY = [*STRATA, "n", "predicted_usd", "observed_usd", "bias_usd", "median_error_usd",
           "median_absolute_error_usd", "n_intervals", "nominal_coverage", "coverage"]


def _records(path):
    """Read one comparable pair of dollar totals per held-out group and scope.

    Parameters
    ----------
    path : pathlib.Path
        CSV containing predictions frozen before observing the held-out totals.

    Returns
    -------
    pandas.DataFrame
        Checked inputs with identifiers preserved as text.
    """
    rows = []
    with Path(path).open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.reader(stream, strict=True)
        header = next(reader, [])
        if sorted(header) != sorted(COLUMNS):
            raise ValueError(f"Expected holdout columns {', '.join(COLUMNS)}")
        for fields in reader:
            row = dict(zip(header, (v.strip() for v in fields), strict=True))
            if any(not row[k] for k in COLUMNS if k not in INTERVAL):
                raise ValueError("Missing holdout group, scope or cost")
            if row["holdout_unit"] not in ("farm", "year", "project") or row["held_out"].lower() != "true":
                raise ValueError("Confirm the entire farm, year or project was held out")
            if row["holdout_unit"] == "year" and not _year(row["holdout_id"]):
                raise ValueError("Expected a four-digit held-out year")
            if row["cps"] not in ("329", "340", "590", "412", "656") or not _year(row["price_year"]):
                raise ValueError("Expected an East Fork practice and a common dollar year")
            basis = {"obligation": "public", "bid": "gross", "invoice": "gross"}
            if basis.get(row["evidence"]) != row["cost_basis"]:
                raise ValueError("Compare public obligations, gross bids and gross invoices separately")
            row.update(held_out=True, cps=int(row["cps"]), price_year=int(row["price_year"]))
            for key in ("predicted_usd", "observed_usd", *INTERVAL):
                value = float(row[key]) if row[key] else None
                if value is not None and (not isfinite(value) or value < 0):
                    raise ValueError(f"Expected finite nonnegative {key}")
                row[key] = value
            level, low, high = (row[k] for k in INTERVAL)
            if any(row[k] is not None for k in INTERVAL):
                if None in (level, low, high) or not 0 < level < 1 or low > high:
                    raise ValueError("Supply a probability and both ordered limits or leave all three blank")
            rows.append(row)

    data = pd.DataFrame(rows, columns=COLUMNS)
    if data.evaluation_id.duplicated().any() or data.duplicated([*STRATA, "holdout_id"]).any():
        raise ValueError("Use unique evaluations and one total per held-out group within each scope")
    return data


def _year(value):
    """Check a year label before normalization.

    Parameters
    ----------
    value : str
        Either the common price basis or a held-out year.

    Returns
    -------
    bool
        Whether the label is a four-digit year.
    """
    return len(value) == 4 and value.isascii() and value.isdecimal() and value[0] != "0"


def validate_costs(path=None):
    """Score independent predictions without fitting costs or treating a bid as a paid expense.

    Parameters
    ----------
    path : pathlib.Path, optional
        Pairs of predicted and observed expenditures in common dollars for the same work.
        The supplier attests to holding out each whole group. The calibration data stay external.

    Returns
    -------
    tuple of pandas.DataFrame
        Normalized input and stratum summaries, both empty without evidence. Signed errors
        are predicted minus observed. Coverage includes endpoints and only scored intervals.
    """
    data = _records(path) if path is not None else pd.DataFrame(columns=COLUMNS)
    scores = []
    for key, group in data.groupby(STRATA):
        intervals = group.dropna(subset=INTERVAL)
        if intervals.nominal_coverage.nunique() > 1:
            raise ValueError("Use one nominal interval probability per stratum")
        coverage = level = None
        if len(intervals):
            level = intervals.nominal_coverage.iloc[0]
            coverage = intervals.observed_usd.between(intervals.lower_usd, intervals.upper_usd).mean()
        errors = group.predicted_usd - group.observed_usd
        scores.append(dict(**dict(zip(STRATA, key)), n=len(group),
                           predicted_usd=fsum(group.predicted_usd), observed_usd=fsum(group.observed_usd),
                           bias_usd=fsum(errors), median_error_usd=errors.median(),
                           median_absolute_error_usd=errors.abs().median(), n_intervals=len(intervals),
                           nominal_coverage=level, coverage=coverage))
    return data, pd.DataFrame(scores, columns=SUMMARY)
