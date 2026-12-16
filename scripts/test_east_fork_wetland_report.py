"""Exercise standalone vector reports on a synthetic, paired routing ledger."""

import re
from xml.etree import ElementTree

import pandas as pd
import pytest

from scripts.east_fork_wetland_report import write_wetland_report


@pytest.fixture
def experiment(tmp_path):
    """Write two matched landscapes with distinct eligible masses.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Temporary output folder.

    Returns
    -------
    pathlib.Path
        Ledger directory.
    """
    sites = pd.DataFrame({"pid": [1322, 1341, 1348, 1358, 1365, 1367, 1374],
                          "pid_down": [1341, 1365, 1365, 1374, 1374, 1374, None]})
    sites.to_csv(tmp_path / "sites.csv", index=False)
    contact, outcomes = [], []
    for i, mass in enumerate([100., 300.]):
        for case, share in (("none", 0), ("half", .5), ("full", 1),
                            ("beta", .3 + .4 * i), ("variable", .4 * i), ("disconnected", .75)):
            for pollutant, factor in (("TN", 1), ("TP", .1), ("TSS", 100)):
                keys = dict(inventory_sha256="b" * 64, landscape_id=i, landscape_seed=31 + i, case=case, pollutant=pollutant)
                eligible = mass * factor
                exposed = eligible * share
                removed = exposed * .4
                contact.append(dict(**keys, wetland_ha=1.25, contributing_ha=89.,
                                    design_kg_yr=eligible, exposed_kg_yr=exposed,
                                    bypassed_kg_yr=eligible - exposed, deep_kg_yr=0., removed_kg_yr=removed))
                passage = .6 if pollutant == "TSS" else .8
                for point, baseline, avoided in (("upper", eligible / 2, 0), ("host", eligible, removed),
                                                 ("lower", eligible * 2, passage * removed)):
                    outcomes.append(dict(**keys, location=point, baseline_kg_yr=baseline,
                                         scenario_kg_yr=baseline - avoided, avoided_kg_yr=avoided,
                                         cost_usd=12500.))
    pd.DataFrame(contact).to_csv(tmp_path / "contact.csv", index=False)
    pd.DataFrame(outcomes).to_csv(tmp_path / "outcomes.csv", index=False)
    return tmp_path


def test_standalone_wetland_report(experiment):
    """Check vector pages, mass-weighted contact and routed pollutant values.

    Parameters
    ----------
    experiment : pathlib.Path
        Synthetic CSV inputs.
    """
    write_wetland_report(experiment)
    html = (experiment / "index.html").read_text(encoding="utf-8")
    pages = [ElementTree.fromstring(svg) for svg in re.findall(r"<svg .*?</svg>", html, re.S)]
    assert len(pages) == 2
    ids = [item.attrib["id"] for page in pages for item in page.iter() if "id" in item.attrib]
    assert len(ids) == len(set(ids))
    assert "<image" not in html and "<script" not in html
    assert all(str(pid) in html for pid in (1322, 1341, 1348, 1358, 1365, 1367, 1374))
    text = list(pages[1].itertext())
    assert all(value in text for value in ("Fixed half", "Positive beta", "Zero or partial", "1322 bypasses"))
    assert all(value in text for value in ("60.0%", "38.40", "30.0%", "64.00", "6.40", "4,800.00"))
    assert "each target 50% contact" in html and "concentration 12" in html
    pdf = (experiment / "wetland.pdf").read_bytes()
    assert pdf.startswith(b"%PDF") and b"/Subtype /Image" not in pdf
    assert len(re.findall(rb"/Type /Page\b", pdf)) == 2


def test_missing_paired_result(experiment):
    """Avoid silently averaging unequal landscape sets.

    Parameters
    ----------
    experiment : pathlib.Path
        Synthetic CSV inputs.
    """
    path = experiment / "outcomes.csv"
    pd.read_csv(path).iloc[1:].to_csv(path, index=False)
    with pytest.raises(ValueError, match="paired"):
        write_wetland_report(experiment)
    assert not (experiment / "wetland.pdf").exists()


def test_single_landscape_and_inventory(experiment):
    """Keep singular labels, avoid misleading negative zeros and reject mixed designs.

    Parameters
    ----------
    experiment : pathlib.Path
        Synthetic CSV inputs.
    """
    for name in ("outcomes", "contact"):
        path = experiment / f"{name}.csv"
        frame = pd.read_csv(path).query("landscape_id == 0")
        if name == "outcomes":
            frame.loc[frame.avoided_kg_yr == 0, "avoided_kg_yr"] = -1e-13
        frame.to_csv(path, index=False)
    write_wetland_report(experiment)
    html = (experiment / "index.html").read_text(encoding="utf-8")
    assert "1 matched landscape." in html and "-0.00" not in html
    assert "same wetland inventory" in html and "illustrative simulation" in html
    frame.loc[0, "inventory_sha256"] = "a" * 64
    frame.to_csv(path, index=False)
    with pytest.raises(ValueError, match="shared wetland inventory"):
        write_wetland_report(experiment)


def test_relabelled_landscape(experiment):
    """A duplicate seed cannot create another independent landscape.

    Parameters
    ----------
    experiment : pathlib.Path
        Two maps with distinct IDs.
    """
    for name in ("outcomes", "contact"):
        path = experiment / f"{name}.csv"
        pd.read_csv(path).assign(landscape_seed=31).to_csv(path, index=False)
    with pytest.raises(ValueError, match="paired"):
        write_wetland_report(experiment)
