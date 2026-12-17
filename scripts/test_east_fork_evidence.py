"""Check the East Fork design records and control inputs without network access."""

from contextlib import closing
import csv
from hashlib import sha256
from math import prod
from pathlib import Path
import sqlite3
from urllib.parse import urlsplit

import pytest
import yaml

from scripts.east_fork_practice_costs import resolve_pricing
from scripts.east_fork_structure_prices import prices
from scripts.east_fork_studies import STUDIES


ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples/east_fork"
EVIDENCE = EXAMPLE / "evidence"


def _rows(path):
    """Read a table without converting identifiers or accepting ragged records.

    Parameters
    ----------
    path : pathlib.Path
        UTF-8 CSV with a header.

    Returns
    -------
    list of dict
        Text records with the original column names.
    """
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        records = list(reader)
        assert records and len(set(reader.fieldnames)) == len(reader.fieldnames), path
        assert all(None not in row and None not in row.values() for row in records), path
        return records


def test_evidence_links_and_decision_status():
    """Keep source leads, confirmed principles and proposed experiments distinct."""
    sources = _rows(EVIDENCE / "source_guide.csv")
    decisions = _rows(EVIDENCE / "decision_register.csv")
    experiments = _rows(EVIDENCE / "experiment_matrix.csv")
    source_ids = {r["id"] for r in sources}
    decision_ids = {r["id"] for r in decisions}
    assert len(source_ids) == len(sources)
    assert source_ids == {s for row in decisions for s in row["evidence_to_consult"].split()}
    assert len(decision_ids) == len(decisions)
    assert {f"D{i:02}" for i in range(1, 32)} <= decision_ids
    for source in sources:
        url = urlsplit(source["url"])
        assert url.scheme == "https" and url.hostname, source["id"]
        assert all(v.strip() for v in source.values()), source["id"]

    confirmed = {"D29", "D30", "D31"}
    assert {r["id"] for r in decisions if r["status"] == "Confirmed design"} == confirmed
    for row in decisions:
        assert (ROOT / row["local_reference"]).is_file(), row["id"]
        for key in ("decision", "baseline_or_design_claim", "basis", "evidence_to_consult",
                    "unresolved_evidence", "alternative_or_sensitivity", "recommended_action",
                    "review_test"):
            assert row[key].strip(), (row["id"], key)
        if row["id"] in confirmed:
            assert row["selected_value_or_rule"] and row["source_locator_and_date"]
        else:
            assert row["status"] == "Under review" and not row["selected_value_or_rule"]

    assert [r["id"] for r in experiments] == [f"E{i}" for i in range(1, 9)]
    for row in experiments:
        assert confirmed <= set(row["decision_ids"].split()) <= decision_ids
        assert row["what_changes"] and row["what_stays_aligned"]
        expected = "Separate future extension" if row["id"] == "E8" else "Primary study proposal"
        assert row["proposed_timing"] == expected
        assert row["demonstration_scope"] and row["interpretation_limit"]
        if row["id"] == "E8":
            assert not row["run_guides"] and not row["result_files"]
        else:
            assert row["run_guides"] and row["result_files"]
            for guide in row["run_guides"].split():
                assert (EXAMPLE / guide).is_file(), (row["id"], guide)


def test_baseline_files():
    """Report any change to the four distributed packages or their reference assets."""
    decisions = {r["id"] for r in _rows(EVIDENCE / "decision_register.csv")}
    rows = _rows(EVIDENCE / "baseline_files.csv")
    paths = {row["path"] for row in rows}
    folders = [spec[0] for spec in STUDIES.values()] + ["plet_rusle/reference"]
    assert sum(len(names) for _, _, names in STUDIES.values()) == 7
    assert sum(len(names) * prod(shape) for _, shape, names in STUDIES.values()) == 3021
    assert len(paths) == len(rows)
    assert paths == {
        path.relative_to(EXAMPLE).as_posix()
        for folder in folders for path in (EXAMPLE / folder).rglob("*")
        if path.suffix.lower() in {".yaml", ".csv", ".gpkg", ".pdf", ".xlsx"}
    }
    for row in rows:
        path = EXAMPLE / row["path"]
        assert row["role"] and row["decision_ids"] and set(row["decision_ids"].split()) <= decisions
        data = path.read_bytes()
        if path.suffix in {".yaml", ".csv"}:
            data = data.replace(b"\r\n", b"\n")
        assert sha256(data).hexdigest() == row["sha256"], (row["path"], row["decision_ids"])


@pytest.mark.parametrize("key", STUDIES)
def test_control_design(key):
    """Check the published comparison grid and the meaning of a TN hit.

    Parameters
    ----------
    key : str
        Control name used by the existing study verification runner.
    """
    relative, shape, names = STUDIES[key]
    folder = EXAMPLE / relative
    study = yaml.safe_load((folder / "study.yaml").read_text(encoding="utf-8"))
    evaluation = yaml.safe_load((folder / study["evaluation"]).read_text(encoding="utf-8"))
    experiment = evaluation["experiment"]
    assert {r["name"] for r in study["strategies"]} == set(names)
    for entry in study["strategies"]:
        if "strategy" in entry:
            strategy = yaml.safe_load((folder / entry["strategy"]).read_text(encoding="utf-8"))
        else:
            strategy = {**study["strategy_defaults"], **entry}
        assert strategy["base_seed"] == 42
        count = strategy["n_realizations"]
        assert experiment.get("inventory_ids", list(range(1, count + 1))) == list(range(1, shape[0] + 1))
        assert shape[0] <= count
    assert evaluation["evaluation_base_seed"] == 901
    assert (experiment["parameter_sets"], experiment["replicates"]) == shape[1:]
    model = yaml.safe_load((folder / evaluation["input_files"]["model_config"]).read_text(encoding="utf-8"))
    draws = experiment.get("parameter_draws", {})
    if folder.name == "stochastic":
        assert draws == {"bmp_fail_rate": {
            "classification": "epistemic", "distribution": "uniform", "low": 0.05, "high": 0.25
        }}
        assert model["bmp_fail_reduction"] == (0.25 if key == "full" else 0.50)
    else:
        assert not draws and model["bmp_fail_rate"] == 0
    assert {m["name"] for m in evaluation["metrics"]} == {"TN_export", "TP_export", "TSS_export"}
    for metric in evaluation["metrics"]:
        assert metric["location_ids"] == ["1"] and metric["paired_baseline"] is True
        assert metric["unit"] == "kg/yr" and metric["temporal_support"] == "annual"
    target, = evaluation["targets"]
    assert target["metric"] == "TN_export" and target["location"] == "1"
    assert target["quantity"] == "change" and target["operator"] == "<="
    assert target["threshold"] == (-42000 if key == "full" else -100)
    assert study["analysis"]["budget_usd"] == (600000 if key == "full" else 20000)


def test_land_cover_evidence():
    """Trace class assumptions to the recorded NLCD source and check HUC overlap."""
    sources = {r["id"]: r for r in _rows(EVIDENCE / "source_guide.csv")}
    for mode in ("deterministic", "stochastic"):
        path = EXAMPLE / "plet_rusle" / mode / "parcels.gpkg"
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
            for code, label, count in [(82, "cropland", 2435), (31, "pastureland", 2), (90, "forest", 2)]:
                prefix = f"NLCD 2024 dominant class {code}; " + sources["S29"]["url"]
                assert db.execute(
                    "SELECT COUNT(*) FROM input_land_cover WHERE value = ? AND instr(notes, ?) = 1",
                    (label, prefix),
                ).fetchone() == (count,)
            assert db.execute(
                "SELECT COUNT(*) FROM parcel_huc WHERE area_fraction < 0.75"
            ).fetchone() == (143,)


def test_cover_example():
    """Reconstruct the one-hectare phosphorus example from shipped rows."""
    folder = EXAMPLE / "statistical/deterministic"
    cfg = yaml.safe_load((folder / "formulation.yaml").read_text(encoding="utf-8"))
    with closing(sqlite3.connect((folder / cfg["parcels"]).as_uri() + "?mode=ro", uri=True)) as db:
        (rate, units), = db.execute(
            "SELECT value, units FROM input_pollutant_load_rate WHERE pollutant = 'TP' AND pid IS NULL"
        )
    assert units == "kg/ha/year" and rate == 1.3
    shares = cfg["pollutant_load_rate_pathway_fractions"]["TP"]
    effects = {row["pathway"]: float(row["value"]) for row in _rows(folder / cfg["bmp_efficiency"])
               if row["cps"] == "340" and row["pollutant"] == "TP"}
    assert shares.keys() == effects.keys()
    assert sum(shares.values()) == pytest.approx(1)
    assert rate * sum(shares[p] * effects[p] for p in shares) == pytest.approx(0.2275)


def test_field_cost_references():
    """Check one complete benchmark per field or installation, leaving CPS 313 unpriced."""
    rates = resolve_pricing()["rates"]
    for cps in (412, 656):
        design = prices(cps, 2)
        rates[str(cps)] = dict(design, resource_usd_ha=design["components_usd_ha"]["fy25_s45_scenario_2"])
    for relative, _, _ in STUDIES.values():
        folder = EXAMPLE / relative
        current = _rows(folder / "bmp_cost.csv")
        assert len(current) == 5 and all(row["cps"] != "313" for row in current)
        for code, rate in rates.items():
            row, = [r for r in current if r["cps"] == code]
            assert row["unit"] == "USD/ha"
            assert row["cost_component"] == f"fy25_s45_scenario_{rate['scenario']}"
            assert row["citations"].endswith(f"fy25-oh-scenarios.pdf#page={rate['s45_page']}")
            assert float(row["value"]) == rate["resource_usd_ha"]
            assert not any(row[k] for k in ("mean", "sd", "min", "p05", "p50", "p95", "max"))
