"""Check cost holdouts on synthetic records without attributing them to local farms."""

import pandas as pd
import pytest

from scripts.east_fork_cost_validation import COLUMNS, SUMMARY, validate_costs


def _row(label, **values):
    """Make a fictional held-out cover crop invoice.

    Parameters
    ----------
    label : str
        Pseudonymous record and farm identifier.
    **values : dict
        Overrides to the default input fields.

    Returns
    -------
    dict
        One complete comparison with optional predictive interval.
    """
    row = dict(evaluation_id=label, holdout_unit="farm", holdout_id=label, held_out=True,
               cps=340, price_year=2025, evidence="invoice", cost_basis="gross", scope="drill",
               predicted_usd=120, observed_usd=100, nominal_coverage="", lower_usd="", upper_usd="")
    return dict(row, **values)


def test_holdout_summary(tmp_path):
    """Separate obligations, bids and invoices, including invoices without intervals.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Folder for a fictional external validation sample.
    """
    rows = [_row("001", nominal_coverage=.9, lower_usd=100, upper_usd=125),
            _row("002", nominal_coverage=.9, lower_usd=60, upper_usd=90, predicted_usd=70),
            _row("003", predicted_usd=101), _row("004", evidence="bid", holdout_id="001"),
            _row("005", evidence="obligation", cost_basis="public", predicted_usd=0),
            _row("006", price_year=2026), _row("007", scope="terminate"), _row("008", cps=329),
            _row("009", holdout_unit="project"), _row("010", holdout_unit="year", holdout_id="2024")]
    path = tmp_path / "observations.csv"
    pd.DataFrame(rows).to_csv(path, index=False)
    data, scores = validate_costs(path)
    assert list(data) == COLUMNS and list(scores) == SUMMARY
    assert data.holdout_id.iloc[0] == "001" and len(scores) == 8
    invoice = scores.loc[scores.n.eq(3)].iloc[0]
    assert invoice.predicted_usd == 291 and invoice.observed_usd == 300 and invoice.bias_usd == -9
    assert invoice.median_error_usd == 1 and invoice.median_absolute_error_usd == 20
    assert invoice.n_intervals == 2 and invoice.nominal_coverage == .9 and invoice.coverage == .5
    assert scores.loc[scores.n.eq(1), ["coverage", "nominal_coverage"]].isna().all().all()
    assert scores.loc[scores.evidence.eq("obligation"), "bias_usd"].item() == -100


def test_no_holdout_data(tmp_path):
    """No external evidence produces headers only.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Folder for an empty input template.
    """
    data, summary = validate_costs()
    assert data.empty and summary.empty
    path = tmp_path / "empty.csv"
    data.to_csv(path, index=False)
    empty, scores = validate_costs(path)
    assert empty.empty and scores.empty and list(empty) == COLUMNS and list(scores) == SUMMARY


def test_invalid_holdouts(tmp_path):
    """Reject leakage, double counting, unmatched cost bases and invalid interval claims.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Folder for intentionally invalid evidence.
    """
    path = tmp_path / "invalid.csv"
    first = _row("one", nominal_coverage=.8, lower_usd=90, upper_usd=150)
    for change in (dict(held_out=False), dict(holdout_unit="field"), dict(holdout_id="one"),
                   dict(evaluation_id="one"), dict(cost_basis="public"), dict(evidence="obligation"),
                   dict(evidence="estimate"), dict(scope="  "), dict(cps=313), dict(price_year=""),
                   dict(holdout_unit="year"), dict(predicted_usd="NaN"), dict(observed_usd=-1),
                   dict(predicted_usd="inf"), dict(lower_usd=0), dict(nominal_coverage=.9),
                   dict(nominal_coverage=.8, lower_usd=110, upper_usd=90),
                   dict(nominal_coverage=80, lower_usd=90, upper_usd=110),
                   dict(nominal_coverage=.95, lower_usd=80, upper_usd=140)):
        pd.DataFrame([first, _row("two", **change)]).to_csv(path, index=False)
        with pytest.raises(ValueError):
            validate_costs(path)
    pd.DataFrame([first]).drop(columns="held_out").to_csv(path, index=False)
    with pytest.raises(ValueError, match="columns"):
        validate_costs(path)
