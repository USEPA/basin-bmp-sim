"""Check the decision figures on known changes in practice choice."""

from itertools import product
import re
from xml.etree import ElementTree

import pandas as pd
import pytest

from scripts.east_fork_decision_report import write_decision_report
from scripts.east_fork_precision import write_precision
from scripts.east_fork_stability import CASES, stability


def _tables(folder, blocks, *, precision=False):
    """Shift the leading practice, include a tie and hold physical plans fixed.

    Parameters
    ----------
    folder : pathlib.Path
        Directory for paired result tables.
    blocks : int
        Number of independent simulation repeats.
    precision : bool
        Include a second block with distinct paired changes when possible.
    """
    rows = []
    for b, i, case, limit, pol, cps in product(range(1, blocks + 1), (1, 2), CASES,
                                              ("matched", "budget"), ("TN", "TP", "TSS"), (329, 340, 590)):
        mass = {329: 80., 340: 100., 590: 130. if i == 1 else 50.}[cps]
        if case != "stochastic" and cps == 590:
            mass = 110. if i == 1 else 120.
        if limit == "budget" and pol == "TP" and cps == 340:
            mass = 130. if i == 1 else 50.
        if precision and b == 2 and pol == "TP" and cps == 590:
            mass -= 40. if case == "stochastic" else 60.
        scale = {"TN": 50, "TP": 1, "TSS": 1200}[pol]
        rows.append(dict(case=case, rule="uniform", limit=limit, pollutant=pol, cps=cps,
                         block=b, inventory=i, landscape_id=1, response_id=1, replicate_id=1,
                         landscape_seed=b, response_seed=b + 10, evaluation_seed=10 * b + i,
                         parameter_set_id=1, bmp_fail_rate=.15, inventory_sha256=f"{i}-{cps}",
                         public_usd=87850.50, crop_ha=2054., baseline_kg_yr=200 * scale,
                         scenario_kg_yr=(200 - mass) * scale, avoided_kg_yr=mass * scale))
    data = pd.DataFrame(rows)
    scores, pairs = stability(data)
    if precision:
        write_precision(folder, data, pairs)
    scores.to_csv(folder / "scores.csv", index=False)
    pairs.to_csv(folder / "pairs.csv", index=False)


@pytest.mark.parametrize("blocks", [1, 2])
def test_decision_report(tmp_path, blocks):
    """Confirm two-sided contrasts, distinct loss measures and precision labels.

    Parameters
    ----------
    tmp_path : pathlib.Path
        New review directory.
    blocks : int
        Number of independent simulation repeats.
    """
    _tables(tmp_path, blocks)
    write_decision_report(tmp_path)
    html = (tmp_path / "index.html").read_text(encoding="utf-8")
    pages = [ElementTree.fromstring(s) for s in re.findall(r"<svg .*?</svg>", html, re.S)]
    assert len(pages) == 3 and "<image" not in html and "<script" not in html
    assert 'href="scores.csv"' in html and 'href="pairs.csv"' in html
    ids = [item.attrib["id"] for page in pages for item in page.iter() if "id" in item.attrib]
    assert len(ids) == len(set(ids))
    leaders, contrasts, loss = [set(p.itertext()) for p in pages]
    assert {"Mean tie", "340", "590", "50.0%", "100.0%"} <= leaders
    assert {"500.00", "-750.00", "50.0%"} <= contrasts
    assert {"0.00", "750.00", "5,750.00", "50.0%"} <= loss
    assert ("One block cannot estimate" in html) == (blocks == 1)
    pdf = (tmp_path / "decisions.pdf").read_bytes()
    assert pdf.startswith(b"%PDF") and b"/Subtype /Image" not in pdf
    assert len(re.findall(rb"/Type /Page\b", pdf)) == 3


@pytest.mark.parametrize("name", ["scores", "pairs"])
def test_missing_nitrogen_comparison(tmp_path, name):
    """Reject a missing practice or paired contrast before writing the report.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Temporary input tables.
    name : str
        Table to truncate.
    """
    _tables(tmp_path, 1)
    path = tmp_path / f"{name}.csv"
    frame = pd.read_csv(path)
    frame[frame.pollutant != "TN"].to_csv(path, index=False)
    with pytest.raises(ValueError, match="paired"):
        write_decision_report(tmp_path)
    assert not (tmp_path / "index.html").exists()


def test_unpaired_contrast(tmp_path):
    """Prevent presenting a forest plot from a different set of paired scores.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Temporary input tables.
    """
    _tables(tmp_path, 2)
    path = tmp_path / "pairs.csv"
    frame = pd.read_csv(path)
    frame["mean"] += 5
    frame.to_csv(path, index=False)
    with pytest.raises(ValueError, match="disagree"):
        write_decision_report(tmp_path)


@pytest.mark.parametrize("maps", [1, 2])
def test_variance_page(tmp_path, maps):
    """Recover shares from variances instead of averaging percentages.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Destination for the test review.
    maps : int
        Number of maps per block.
    """
    _tables(tmp_path, 2)
    rows = []
    keys = ["between_inventories", "within_combination"]
    if maps == 1:
        keys.extend(["between_parameter_sets", "parameter_inventory_interaction"])
    else:
        keys.extend(["between_factor", "between_response", "factor_inventory_interaction", "factor_response_interaction",
                     "response_inventory_interaction", "factor_response_inventory_interaction"])
    for code, pol, block in product((340, 590), ("TN", "TP", "TSS"), (1, 2)):
        sizes = dict.fromkeys(keys, 0.)
        if pol != "TP":
            sizes["between_inventories"] = 1. if block == 1 else 0.
            sizes["within_combination"] = 0. if block == 1 else 4.
        for key, value in sizes.items():
            rows.append(dict(case="clustered", rule="uniform", limit="matched", block=block,
                             pollutant=pol, cps=code, component=key, variance=value, levels=maps,
                             rms_within_factor_inventory_sd=sizes["between_inventories"] ** .5))
    pd.DataFrame(rows).to_csv(tmp_path / "variance.csv", index=False)
    (tmp_path / "enrollment.csv").write_text("example", encoding="utf-8")
    write_decision_report(tmp_path)
    html = (tmp_path / "index.html").read_text(encoding="utf-8")
    assert 'href="variance.csv"' in html and 'href="enrollment.csv"' in html
    pages = re.findall(r"<svg .*?</svg>", html, re.S)
    assert len(pages) == 4
    values = set(ElementTree.fromstring(pages[3]).itertext())
    assert {"20.0%", "80.0%", "—"} <= values
    assert ("0.71" in values) == (maps == 2)
    assert ("Map × response × plan" in values) == (maps == 2)
    assert ("Parameter set" in values) == (maps == 1)
    pd.DataFrame(rows[:-1]).to_csv(tmp_path / "variance.csv", index=False)
    with pytest.raises(ValueError, match="variance components"):
        write_decision_report(tmp_path)


@pytest.mark.parametrize("blocks", [1, 2])
def test_phosphorus_precision_page(tmp_path, blocks):
    """Distinguish the signed practice gap from successive changes on paired draws.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Temporary result directory.
    blocks : int
        One display without error estimates and one with an unstable sign.
    """
    _tables(tmp_path, blocks, precision=True)
    write_decision_report(tmp_path)
    html = (tmp_path / "index.html").read_text(encoding="utf-8")
    for table in ("precision", "block_pairs", "response_pairs"):
        assert f'href="{table}.csv"' in html
    pages = re.findall(r"<svg .*?</svg>", html, re.S)
    assert len(pages) == 4
    labels = set(ElementTree.fromstring(pages[-1]).itertext())
    assert {"329   No-till", "340   Cover crops", "Change from prior case", "—"} <= labels
    if blocks == 1:
        assert {"-10.00", "-25.00", "10.00", "-15.00"} <= labels
        assert not any("±" in label for label in labels)
    else:
        # The two no-till contrasts are -10 and +30. Their adjacent
        # changes are -25 and -5, which have a smaller standard error.
        assert {"10.00 ± 20.00*", "-15.00 ± 10.00", "30.00 ± 20.00"} <= labels


def test_invalid_phosphorus_precision(tmp_path):
    """Reject misaligned means, incorrect changes and impossible error estimates.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Temporary result directory.
    """
    _tables(tmp_path, 2, precision=True)
    path = tmp_path / "precision.csv"
    frame = pd.read_csv(path)
    row = frame.query("pollutant == 'TP' and left_cps == 329 and right_cps == 590 "
                      "and case == 'combined' and limit == 'matched'").index.item()
    for column, value in (("previous", "clustered"), ("step_kg_yr", 5.), ("step_mcse_kg_yr", -1.), ("mean", 0.)):
        changed = frame.copy()
        changed.loc[row, column] = value
        changed.to_csv(path, index=False)
        with pytest.raises(ValueError, match="phosphorus"):
            write_decision_report(tmp_path)
    assert not (tmp_path / "index.html").exists()
