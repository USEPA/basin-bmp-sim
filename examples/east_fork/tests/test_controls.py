"""Check controls in the East Fork example."""

from __future__ import annotations

import csv
import json
import math
import sqlite3
from collections import Counter
from contextlib import closing
from copy import deepcopy
from hashlib import sha256
from itertools import product
from math import prod
from pathlib import Path
from urllib.parse import urlsplit

import numpy as np
import pytest
import yaml

from basin_bmp_sim.bmp_generation.strategy import BMPStrategy
from basin_bmp_sim.common.random_streams import experiment_evaluation_seed
from basin_bmp_sim.config.strategy import resolve_strategy
from basin_bmp_sim.config.study import prepare_study
from examples.east_fork.tools.archive import compare, grid, summarize
from examples.east_fork.tools.rates import quantile_mean, resolve_pricing
from examples.east_fork.tools.records import STUDIES, footprint, huc_delivery
from examples.east_fork.tools.structures import prices
from examples.east_fork.tools.verify import (
    REQUIRED_RESULTS,
    _digest,
    _files,
    check_inputs,
    verify_demo,
    verify_review,
)

ROOT = Path(__file__).resolve().parents[3]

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


@pytest.mark.parametrize("model", ["plet_rusle", "statistical"])
@pytest.mark.parametrize("mode", ["deterministic", "stochastic"])
def test_east_fork_field_hosts_and_treated_areas(model, mode, tmp_path):
    """Retain the full source network and verify crop-only field placement.

    Parameters
    ----------
    model : str
        East Fork annual formulation directory.
    mode : str
        Fixed or stochastic input directory.
    tmp_path : pathlib.Path
        Isolated location for study preflight.
    """
    folder = EXAMPLE / model / mode
    reference = EXAMPLE / "plet_rusle" / mode / "parcels.gpkg"
    with closing(sqlite3.connect(reference.as_uri() + "?mode=ro", uri=True)) as db:
        land = dict(db.execute("SELECT CAST(pid AS TEXT), value FROM input_land_cover"))
        links = dict(db.execute("SELECT CAST(pid AS TEXT), CAST(pid_down AS TEXT) FROM parcel_down"))
    assert Counter(land.values()) == {"cropland": 2435, "forest": 28, "pastureland": 76, "urban": 24}
    assert len(links) == 2512
    with closing(sqlite3.connect((folder / "animal_operations.gpkg").as_uri() + "?mode=ro", uri=True)) as db:
        hosts = {row[0] for row in db.execute("SELECT CAST(pid AS TEXT) FROM afo_operations")}
    assert hosts == {"1", "3"}
    eligible = {pid for pid, value in land.items() if value == "cropland"} - hosts
    assert len(eligible) == 2433

    plan = prepare_study(folder / "study.yaml", tmp_path / "proposed")[2]
    experiment = yaml.safe_load((folder / "evaluation.yaml").read_text(encoding="utf-8"))["experiment"]
    placements = 0
    for entry in plan["strategies"]:
        source = Path(entry["strategy"])
        raw = yaml.safe_load(entry.get("inline_strategy") or source.read_text(encoding="utf-8"))
        assert "eligibility_table" in raw["parcel_source"]
        resolved = resolve_strategy(raw, source.parent)
        codes = {p["cps"] for p in resolved["practices"]}
        assert codes in ({340}, {329, 340, 590})
        parcels = {r["pid"]: r for r in resolved["parcels"]}
        assert parcels.keys() == land.keys()
        assert {pid: r["downstream_pid"] for pid, r in parcels.items() if r["downstream_pid"]} == links
        for pid, row in parcels.items():
            assert set(row["eligible_cps"]) == (codes if pid in eligible else set())
        assert math.fsum(parcels[pid]["area_ha"] for pid in eligible) == pytest.approx(48017.37, abs=.01)

        strategy = BMPStrategy(resolved)
        for rid in experiment.get("inventory_ids", range(1, strategy.n_realizations + 1)):
            inventory = strategy.generate(rid, strategy.worker_seed(rid))
            assert inventory["bmp_count"] == resolved["max_placements"]
            placements += inventory["bmp_count"]
            for placement in inventory["placements"]:
                pid, design = placement["pid"], placement["design"]
                assert pid in eligible and placement["cps"] in codes
                assert design["treated"] == [{"pid": pid, "fraction": 1.}]
                assert design["cost_quantity_ha"] == pytest.approx(parcels[pid]["area_ha"])
    assert placements == (60 if model == "plet_rusle" else 90 if mode == "deterministic" else 70000)


def test_quantile_mean_integrates_uneven_segments():
    """The low and high tails contribute according to probability mass."""
    assert quantile_mean({"min": 0, "p10": 2, "p50": 4, "max": 6}) == pytest.approx(3.8)
    assert quantile_mean({"min": 35, "p05": 40, "p50": 52, "p95": 72, "max": 85}) == pytest.approx(54.4)
    for extra in ({"p50": -1}, {"p05": 11}, {"p100": 5}, {"p50": np.nan}):
        with pytest.raises(ValueError):
            quantile_mean({"min": 0, "max": 10, **extra})


def test_full_field_area_counts_overlap_once():
    """Two practices on a single field have one physical footprint."""
    parcel = dict(pid="7", design=dict(family="infield", cost_quantity_ha=2.5,
                                      treated=[dict(pid="7", fraction=1.)]))
    second = deepcopy(parcel)
    inventory = dict(placements=[parcel, second])
    assert footprint(inventory) == dict(host_ids="7", placements=2, unique_area_ha=2.5,
                                        placement_area_ha=5.)
    second["design"]["cost_quantity_ha"] = 1.
    with pytest.raises(ValueError, match="whole-field"):
        footprint(inventory)
    second["design"]["cost_quantity_ha"] = 2.5
    second["design"]["treated"][0]["fraction"] = .5
    with pytest.raises(ValueError, match="whole-field"):
        footprint(inventory)


def _cell(i, reduction, cost, replicate=1):
    """Make a fully specified synthetic simulation coordinate.

    Parameters
    ----------
    i : int
        Inventory number.
    reduction : float
        Delivered annual benefit for TN.
    cost : float
        Total inventory price.
    replicate : int
        Conditional replicate number.

    Returns
    -------
    dict
        One annual evaluation for a fixed parameter set.
    """
    return dict(inventory_id=i, parameter_set_id=1, replicate_id=replicate,
                seed=experiment_evaluation_seed(901, 1, i, replicate), inventory_seed=42 + i,
                inventory_sha256=str(i), host_ids=str(i), placements=1, cost_usd=cost,
                unique_area_ha=1., placement_area_ha=1., TN_baseline=1000., TN_scenario=1000. - reduction,
                TP_baseline=10., TP_scenario=12., TSS_baseline=200., TSS_scenario=194.)


def test_grid_reorders_rows_and_rejects_partial_or_changed_designs():
    """Misaligned seeds, missing cells and changing prices invalidate pairing."""
    a = _cell(1, 150, 10)
    b = _cell(1, 160, 10, 2)
    assert grid([b, a], (1, 1, 2)) == [a, b]
    for cells in ([a], [a, a], [a, dict(b, seed=0)], [a, dict(b, cost_usd=11)]):
        with pytest.raises(ValueError):
            grid(cells, (1, 1, 2))


def test_thresholds_are_inclusive_and_reductions_keep_their_sign():
    """One joint hit and two marginal hits out of three."""
    rows = [_cell(1, 100, 20000), _cell(2, 101, 20000.01), _cell(3, 99, 0)]
    measures, events = summarize(rows, (3, 1, 1), 100, 20000)
    assert measures["TP_reduction"] == -2
    assert measures["TSS_reduction"] == 6
    assert measures["TN_reduction"] == 100
    assert measures["target_hits"] == measures["affordable_hits"] == 2
    assert measures["joint_estimate"] == pytest.approx(1 / 3)
    assert events["joint"].ravel().tolist() == [True, False, False]
    for field in ("cost_usd", "TN_baseline", "TSS_scenario"):
        with pytest.raises(ValueError):
            summarize([dict(rows[0], **{field: float("nan")})], (1, 1, 1), 100, 20000)


def test_paired_contrasts_preserve_ties_and_rank_within_case():
    """Paired differences keep uncertainty even when the hit counts are equal."""
    a = ("statistical", "fixed", "329")
    b = ("statistical", "fixed", "340")
    c = ("statistical", "variable", "329")
    before = {a: [_cell(1, 105, 100), _cell(2, 80, 110)],
              b: [_cell(1, 120, 100), _cell(2, 80, 110)],
              c: [_cell(1, 180, 100), _cell(2, 175, 110)]}
    after = deepcopy(before)
    after[a] = [_cell(1, 95, 100), _cell(2, 145, 110)]
    rows = compare(before, after, (2, 1, 1), matched=True)
    assert [r["TN_reduction_rank"] for r in rows[:3]] == [2, 1, -1]
    assert [r["joint_estimate_rank"] for r in rows[:3]] == [1, 1, 0]
    assert rows[2]["joint_estimate"] == 0
    assert rows[2]["joint_mcse"] == pytest.approx(1 / np.sqrt(2))
    assert "joint_estimate_rank" not in rows[-1]
    after[a][0]["inventory_sha256"] = "changed"
    with pytest.raises(ValueError, match="pairing"):
        compare(before, after, (2, 1, 1), matched=True)
    assert compare(before, after, (2, 1, 1))[2]["TN_reduction"] == 27.5
    after[a][0]["inventory_seed"] += 1
    with pytest.raises(ValueError, match="pairing"):
        compare(before, after, (2, 1, 1))


def test_input_and_output_integrity(tmp_path):
    """Detect edits and missing files, allow user extras and protect previous output.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Temporary copies and intentionally incomplete output.
    """
    assert len(check_inputs()) == 71
    demo = tmp_path / "demonstration"
    demo.mkdir()
    index = demo / "inputs.csv"
    index.write_bytes(b"path,sha256\nmissing.csv,abc\n")
    original = _digest(index, normalize=True)
    index.write_bytes(index.read_bytes().replace(b"\n", b"\r\n"))
    assert original == _digest(index, normalize=True) and original != _digest(index)
    (tmp_path / "missing.csv").write_text("wrong")
    with pytest.raises(ValueError, match="missing.csv"):
        check_inputs(tmp_path)

    folder = tmp_path / "result"
    for key in REQUIRED_RESULTS:
        path = folder / key
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"original")
    manifest = dict(inputs=check_inputs(), results=_files(folder))
    (folder / "manifest.json").write_text(json.dumps(manifest))
    (folder / "personal_notes.txt").write_text("keep")
    verify_demo(folder)
    assert (folder / "personal_notes.txt").read_text() == "keep"
    (folder / "models.csv").write_bytes(b"changed")
    with pytest.raises(ValueError, match="models.csv"):
        verify_demo(folder)
    (folder / "models.csv").unlink()
    with pytest.raises(ValueError, match="models.csv"):
        verify_demo(folder)


def test_earlier_cost_review(tmp_path):
    """Accept the exact earlier input set and reject even one changed fingerprint.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Temporary manifest with original reference table and index digests.
    """

    inputs = check_inputs()
    manifest = tmp_path / "manifest.json"
    inputs["evidence/decision_register.csv"] = "d65bf8ddd5a6032c51a28ee78b0925c0b5e30bf07538a7c4278a3d689377b544"
    inputs["evidence/experiment_matrix.csv"] = "47fe2392fa91f77f123f96755a1206509ed71a77c9c8c63c9604953e76d42766"
    inputs["demonstration/inputs.csv"] = "077ecf8d924124f50c8d628d0702140b6d16486b08c7c954a731d3990c56e069"
    manifest.write_text(json.dumps(dict(inputs=inputs, results={})))
    verify_review(tmp_path, [])
    mixed = dict(inputs)
    mixed["evidence/experiment_matrix.csv"] = check_inputs()["evidence/experiment_matrix.csv"]
    manifest.write_text(json.dumps(dict(inputs=mixed, results={})))
    with pytest.raises(ValueError, match="differs"):
        verify_review(tmp_path, [])

    for model in ("statistical", "plet_rusle"):
        inputs[f"{model}/deterministic/bmp_cost.csv"] = "66a63c652b0a572392883a73b3ea1cebd947ce702213ecbc9820abc5adebbdba"
        inputs[f"{model}/stochastic/bmp_cost.csv"] = "2db809db6337669c3b87d240f76e42b0ef0f57ec03dc4560e38e9cae0532b8d6"
    inputs["evidence/baseline_files.csv"] = "722bc00253bfd4e02d16944ad0bfe0185218e350c5954c1a0c52ca4a080bfca0"
    inputs["demonstration/inputs.csv"] = "78c81f2d67e6dbaff63a3a35bd6b8af92d2a6edb0d364895580ebad615d5672a"
    manifest.write_text(json.dumps(dict(inputs=inputs, results={})))
    verify_review(tmp_path, [])

    for mode in ("deterministic", "stochastic"):
        digest = inputs.pop(f"practices/legacy/{mode}.csv")
        for model in ("statistical", "plet_rusle"):
            inputs[f"{model}/{mode}/bmp_cost.csv"] = digest
    inputs["evidence/baseline_files.csv"] = "5553e1cf9cbfce9924f66d30b876d76b8ede8c04fc79b7382e5c7e48c5a5f871"
    inputs["evidence/decision_register.csv"] = "ff30d5022ae321fec3afe4670aaddc59bc5ba9609185bd2b99f94b9f216cd94a"
    inputs["demonstration/inputs.csv"] = "c71fb23e5586d76bab25a703588be61dda15360cfa1bd3ee54472813b46626ab"
    manifest.write_text(json.dumps(dict(inputs=inputs, results={})))
    verify_review(tmp_path, [])
    inputs["practices/cost_inputs.csv"] = "0" * 64
    manifest.write_text(json.dumps(dict(inputs=inputs, results={})))
    with pytest.raises(ValueError, match="differs"):
        verify_review(tmp_path, [])


def test_evidence_covers_all_design_decisions():
    """Keep every decision addressable in the review."""
    docs = Path(__file__).resolve().parents[1] / "demonstration"
    evidence = (docs / "evidence.md").read_text(encoding="utf-8")
    for i in range(1, 32):
        assert f"D{i:02} ·" in evidence


def test_run_guide(tmp_path):
    """Match the documented commands and input boundaries to the two catalogs.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Fresh output paths for the framework's study preparation.
    """
    primary = _rows(EXAMPLE / "studies.csv")
    assert [(r["scope"], r["study"], int(r["evaluations"])) for r in primary] == [
        ("watershed", "examples/east_fork/watershed/study.yaml", 36),
        ("fivemile", "examples/east_fork/fivemile/study.yaml", 48),
        ("livestock", "examples/east_fork/livestock/study_stat.yaml", 1),
        ("livestock", "examples/east_fork/livestock/study_stat_animals.yaml", 1),
    ]
    by_study = {r["study"]: r for r in _rows(EXAMPLE / "research/studies.csv")}
    comparisons = [
        by_study["examples/east_fork/watershed/study_combined.yaml"],
        by_study["examples/east_fork/monitoring/study.yaml"],
        by_study["examples/east_fork/livestock/study_treatment.yaml"],
    ]
    assert [int(r["evaluations"]) for r in comparisons] == [72, 64, 4]

    # Keep the copyable command pairs in sync with the two catalogs.
    guide = (EXAMPLE / "studies.md").read_text(encoding="utf-8")
    commands = [line.split() for line in guide.splitlines() if line.startswith("basin-bmp-")]
    expected = []
    for row in primary + comparisons:
        _, _, plan, assets, _ = prepare_study(ROOT / row["study"], tmp_path / row["output"])
        assert len(plan["strategies"]) == int(row["strategies"])
        animals = row["scope"] in {"watershed", "afo_treatment"} or row["study"].endswith("_animals.yaml")
        assert ("evaluation:animal_operations" in assets) == animals
        diagnostics = ["--diagnostics"] if row["scope"] in {"livestock", "afo_treatment"} else []
        expected.append(["basin-bmp-run", row["study"], row["output"]])
        expected.append(["basin-bmp-report", *diagnostics, row["output"]])
    assert commands == expected


def _check_catalog_row(row, key):
    """Check digests and independently derive the annual evaluation count.

    Parameters
    ----------
    row : dict
        One record from a published catalog.
    key : str
        Column containing the repository-relative entry point.

    Returns
    -------
    int
        Number of annual evaluations across all strategies and blocks.
    """
    source = ROOT / row[key]
    study = yaml.safe_load(source.read_bytes())
    evaluation = source.parent / study["evaluation"]
    for column, path in ((key, source), ("evaluation", evaluation)):
        assert _digest(path, normalize=True) == row[column + "_sha256"], path
    settings = yaml.safe_load(evaluation.read_bytes())
    assert settings["factory"] == "basin_bmp_sim.science.annual.evaluator:create_evaluator"
    assert row["retention"] == study["execution"]["retention"]
    assert int(row["strategies"]) == len(study["strategies"])
    blocks = study.get("independent_replications", {}).get("count", 1)
    assert int(row["blocks"]) == blocks
    experiment = settings.get("experiment", {})
    inventories = 0
    for entry in study["strategies"]:
        config = dict(study.get("strategy_defaults", {}))
        config.update(yaml.safe_load((source.parent / entry["strategy"]).read_bytes())
                      if "strategy" in entry else entry)
        inventories += (len(experiment["inventory_ids"]) if "inventory_ids" in experiment
                        else config["n_realizations"])
    count = blocks * inventories * experiment.get("parameter_sets", 1) * experiment.get("replicates", 1)
    assert count == int(row["evaluations"]), source
    if key == "configuration":
        model = evaluation.parent / settings["input_files"]["model_config"]
        assert _digest(model, normalize=True) == row["model_sha256"], model
        assert row["report_flags"] == ("--diagnostics" if settings.get("diagnostics") else "")
    return count


def test_published_study_index():
    """Check both catalogs against the study files and recompute evaluation counts."""
    rows = _rows(EXAMPLE / "studies.csv") + _rows(EXAMPLE / "research/studies.csv")
    paths = {ROOT / r["study"] for r in rows}
    assert paths == set(EXAMPLE.rglob("study*.yaml"))
    assert len(paths) == len(rows) == len({r["output"] for r in rows}) == 81
    assert sum(r["retention"] == "detailed" for r in rows) == 76
    counts = Counter()
    for row in rows:
        counts[row["scope"]] += _check_catalog_row(row, "study")
    assert counts["fivemile_programs"] == 272 and counts["fivemile_targeting"] == 192
    assert counts["afo_treatment"] == counts["afo_recovery"] == 4
    assert counts["afo_coverage"] == 96
    assert counts["afo_inventory"] == 80
    assert counts["monitoring"] == 64
    assert counts["watershed_uncertainty"] == 100
    assert counts["attainment"] == 1920
    assert counts["controls"] == 69 and counts["original"] == 3021
    assert counts["factorial"] == 768


def test_empirical_case_index(tmp_path):
    """Check optional entry points, referenced inputs and evidence links.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Fresh output paths for study preparation without model execution.
    """
    folder = EXAMPLE / "empirical"
    rows = _rows(folder / "cases.csv")
    entries = {ROOT / row["configuration"] for row in rows}
    assert entries == set((folder / "cases").rglob("*.yaml"))
    assert len(entries) == len(rows) == len({r["output"] for r in rows}) == 20
    total = 0
    for row in rows:
        path = ROOT / row["configuration"]
        assert path == folder / "cases" / (row["case"] + ".yaml")
        assert Path(row["output"]).is_relative_to("outputs/east_fork/empirical")
        total += _check_catalog_row(row, "configuration")
        prepare_study(path, tmp_path / row["case"])
    assert total == 965
    for row in _rows(folder / "evidence.csv"):
        assert (folder / row["details"]).is_file(), row["details"]


def test_watershed_uncertainty_design(tmp_path):
    """Keep the fixed plan, variable plans and two model controls comparable.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Unused destinations for native framework preflight.
    """
    folder = EXAMPLE / "watershed"
    studies, evaluations = {}, {}
    for case in ("implementation", "science", "combined", "plet", "delivery"):
        path = folder / f"study_{case}.yaml"
        _, _, plan, _, _ = prepare_study(path, tmp_path / case)
        studies[case] = yaml.safe_load(path.read_bytes())["strategies"]
        evaluations[case] = yaml.safe_load(Path(plan["evaluation"]).read_bytes())

    combined = studies["combined"]
    assert [row["name"] for row in combined] == ["mixed_100", "mixed_300", "cover_300"]
    assert studies["implementation"][:3] == combined
    assert studies["science"] == [combined[1]]
    science = evaluations["science"]
    assert science["experiment"].pop("inventory_ids") == [1]
    assert science == evaluations["combined"]
    experiment = science["experiment"]
    assert (experiment["parameter_sets"], experiment["replicates"]) == (4, 2)
    draws = experiment["parameter_draws"]
    assert draws["landscape_seed"]["distribution"] == "crossed"
    assert len(set(draws["landscape_seed"]["values"])) == 2
    assert draws["response_seed"]["distribution"] == "seed"
    assert evaluations["implementation"]["experiment"] == {"parameter_sets": 1, "replicates": 1}
    assert evaluations["implementation"]["targets"] == science["targets"]

    # Reassess the same completed runs, preserving targets and benefit units.
    analysis = yaml.safe_load((folder / "analysis_700k.yaml").read_bytes())
    main = yaml.safe_load((folder / "study_combined.yaml").read_bytes())["analysis"]
    assert main["budget_usd"] == 600000
    assert analysis["targets"] == science["targets"]
    assert analysis["cost_effectiveness"] == main["cost_effectiveness"]
    assert analysis["budget_usd"] == 700000 and analysis["analysis_mode"] == "records"
    catalog = _rows(EXAMPLE / "research/studies.csv")
    dest, = [r["output"] for r in catalog if r["study"].endswith("/watershed/study_combined.yaml")]
    assert [(s["name"], (folder / s["results_dir"]).resolve()) for s in analysis["strategies"]] == [
        (s["name"], ROOT / dest / "runs" / s["name"]) for s in combined
    ]

    # Only the cost table changes between these two strategies.
    ref = yaml.safe_load((folder / "strategy_mixed_300.yaml").read_bytes())
    shock = yaml.safe_load((folder / "strategy_price_up.yaml").read_bytes())
    original = {int(r["cps"]): float(r["value"]) for r in _rows(folder / ref.pop("cost_table"))}
    higher = {int(r["cps"]): float(r["value"]) for r in _rows(folder / shock.pop("cost_table"))}
    assert ref == shock
    assert higher == pytest.approx({cps: 1.1 * original[cps] for cps in (329, 340, 590)})

    balance = EXAMPLE / "science/balance"
    reference = yaml.safe_load((balance / "evaluation.yaml").read_bytes())
    reference.pop("input_files")
    strategy = yaml.safe_load((balance / "study.yaml").read_bytes())["strategies"][0]
    for case in ("plet", "delivery"):
        entry, = studies[case]
        assert entry["name"] == strategy["name"]
        assert (folder / entry["strategy"]).resolve() == (balance / strategy["strategy"]).resolve()
        evaluations[case].pop("input_files")
        assert evaluations[case] == reference


def test_watershed_fields_and_delivery():
    """Check adoption masks, shared rate distributions and the single erosion adjustment."""
    data = EXAMPLE / "data/watershed"
    variable = yaml.safe_load((EXAMPLE / "watershed/formulation_variable.yaml").read_bytes())
    assert (EXAMPLE / "watershed" / variable["parcels"]).resolve() == data / "fields.gpkg"
    assert variable["load_group_probability"] == 0.7
    with closing(sqlite3.connect((data / "fields.gpkg").as_uri() + "?mode=ro", uri=True)) as db:
        full = set(db.execute("SELECT pid,cps FROM field_eligibility_mixed"))
        prior = set(db.execute("SELECT pid,cps FROM eligible_after_prior"))
        willing = set(db.execute("SELECT pid,cps FROM eligible_participants"))
        assert willing < prior < full
        assert Counter(c for _, c in full) == {329: 2433, 340: 2433, 590: 2433}
        assert Counter(c for _, c in prior) == {329: 957, 340: 2272, 590: 2433}
        participants = {pid for pid, _ in willing}
        assert len(participants) == 1234
        assert willing == {(pid, cps) for pid, cps in prior if pid in participants}

        base = EXAMPLE / "statistical/stochastic/parcels.gpkg"
        db.execute("ATTACH DATABASE ? AS original", (base.as_uri() + "?mode=ro",))
        columns = "pollutant,value,mean,sd,min,p05,p10,p25,p50,p75,p90,p95,max,units"
        curves = set(db.execute(f"SELECT {columns} FROM original.input_pollutant_load_rate"))
        assert set(db.execute(f"SELECT DISTINCT {columns} FROM input_pollutant_load_rate")) == curves
        groups = db.execute(
            "SELECT r.pid, r.pollutant, r.sample_group, h.huc_id FROM input_pollutant_load_rate r "
            "JOIN original.parcel_huc h ON h.pid = r.pid"
        ).fetchall()
        assert len(groups) == 2563 * 3
        assert len({g for _, _, g, _ in groups}) == 18 * 3
        assert all(g == f"{h}:{pol}" for _, pol, g, h in groups)

    ratios = huc_delivery()
    with closing(sqlite3.connect((data / "delivery.gpkg").as_uri() + "?mode=ro", uri=True)) as db:
        rows = db.execute(
            "SELECT h.huc_id, l.value, s.value FROM parcel_huc h JOIN input_land_cover l USING(pid) "
            "LEFT JOIN input_sediment_delivery_ratio s USING(pid)"
        ).fetchall()
        assert len(rows) == 2563 and sum(cover == "urban" for _, cover, _ in rows) == 24
        assert db.execute("SELECT value FROM input_sediment_delivery_ratio WHERE pid IS NULL").fetchall() == [(1.,)]
        for huc, cover, value in rows:
            if cover == "urban":
                assert value is None
            else:
                assert value == pytest.approx(ratios[huc]["delivery_ratio"])


def test_nutrient_attainment_design(tmp_path):
    """Keep conditional averages, paired payments and joint targets identifiable.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Unused output paths for native study preflight.
    """
    folder = EXAMPLE / "fivemile/attainment"
    inputs = yaml.safe_load((folder / "evaluation.yaml").read_bytes())
    base = yaml.safe_load((EXAMPLE / "equal_budget/evaluation.yaml").read_bytes())
    assert inputs["targets"] == base["targets"][:2]
    assert inputs["metrics"] == base["metrics"]
    assert (folder / inputs["input_files"]["model_config"]).resolve() == EXAMPLE / "equal_budget/formulation.yaml"
    assert inputs["evaluation_base_seed"] != base["evaluation_base_seed"]
    exp = inputs["experiment"]
    assert (exp["parameter_sets"], exp["replicates"]) == (4, 4)
    levels = exp["parameter_draws"]["landscape_seed"]["values"]
    assert len(levels) == 2
    assert set(levels).isdisjoint(base["experiment"]["parameter_draws"]["landscape_seed"]["values"])
    pairs = _rows(folder / "thresholds.csv")
    assert len(pairs) == 9
    assert {(int(p["tn_kg_yr"]), int(p["tp_kg_yr"])) for p in pairs} == {
        (n, p) for n in (1000, 2000, 3000) for p in (50, 100, 150)
    }
    assert [(int(p["tn_kg_yr"]), int(p["tp_kg_yr"])) for p in pairs if p["reference"] == "1"] == [(2000, 100)]

    goals = {r["metric"]: float(r["mcse_goal"]) for r in _rows(folder / "precision.csv")}
    assert goals == {"TP_gap": 2.5, "attainment": 0.02}

    schedules = []
    for rule in ("uniform", "area", "drainage"):
        source = folder / f"study_{rule}.yaml"
        _, _, plan, _, _ = prepare_study(source, tmp_path / rule)
        study = yaml.safe_load(source.read_bytes())
        analysis = study["analysis"]
        assert analysis["budget_usd"] == 87990 and analysis["analysis_mode"] == "records"
        assert {o["metric"] for o in analysis["objectives"]} == {"TN_export", "TP_export"}
        assert all(o["direction"] == "decrease" and o["quantity"] == "change" for o in analysis["objectives"])
        seeds = plan["replication_seeds"]
        assert len(seeds) == 8
        assert len({s["evaluation_base_seed"] for s in seeds}) == 8
        assert len({x for s in seeds for x in s["crossed_values"]["landscape_seed"]}) == 16
        physical = [set(s["strategy_base_seeds"].values()) for s in seeds]
        assert all(len(p) == 1 for p in physical) and len(set.union(*physical)) == 8
        schedules.append([(s["evaluation_base_seed"], s["crossed_values"], p) for s, p in zip(seeds, physical)])
        comparisons = plan["independent_replications"]["comparisons"]
        assert {p["right"] for p in comparisons if p["left"] == f"{rule}_329"} == {
            f"{rule}_{suffix}" for suffix in ("340", "590_2522", "590_2864", "590_3314")
        }
        actual = {}
        for entry in plan["strategies"]:
            config = yaml.safe_load(entry["inline_strategy"])
            # A by-parameter-set average may contain only one physical plan.
            assert config["n_realizations"] == 1 and config["budget_usd"] == analysis["budget_usd"]
            assert config["parcel_source"].get("weight_table") == (None if rule == "uniform" else f"weight_{rule}")
            code = config["practices"][0]["cps"]
            rates = {int(r["cps"]): float(r["value"]) for r in _rows(Path(config["cost_table"]))}
            actual[entry["name"].removeprefix(rule + "_")] = (code, rates[code])
        assert actual == {"329": (329, 18.15), "340": (340, 65.91), "590_2522": (590, 25.22),
                          "590_2864": (590, 28.64), "590_3314": (590, 33.14)}
    assert schedules[0] == schedules[1] == schedules[2]


def test_tools_leave_execution_to_the_framework():
    """Keep the optional code outside the package and prevent another experiment launcher."""
    import ast

    assert not list((ROOT / "scripts").glob("*east_fork*.py"))
    for folder in (ROOT / "src", EXAMPLE / "tools"):
        for path in folder.rglob("*.py"):
            tree = ast.parse(path.read_bytes(), filename=str(path))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    modules = [alias.name for alias in node.names]
                elif isinstance(node, ast.ImportFrom):
                    modules = [node.module or ""]
                else:
                    continue
                if folder.name == "src":
                    assert not any(name.startswith("examples.east_fork") for name in modules), path
                else:
                    assert not any(name.startswith(("scripts.east_fork", "scripts.prepare_east_fork",
                                                    "subprocess", "matplotlib", "basin_bmp_sim.execution.study",
                                                    "basin_bmp_sim.execution.stream_inventory"))
                                   for name in modules), path


def test_detailed_control_export(tmp_path):
    """Reconstruct the short decision grid with both strategy names in their published order.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Fresh output and staged study copy.
    """
    from basin_bmp_sim.execution.study import run_study
    from examples.east_fork.tools.archive import study_records
    from examples.east_fork.tools.cases import collect_control, prepare_control

    name = "statistical_deterministic"
    prepare_control(tmp_path, name)
    source = tmp_path / ("copy_" + name) / "study.yaml"
    run_study(source, tmp_path / name)
    collect_control(tmp_path, name)
    grids = study_records(tmp_path, name)
    assert len(grids) == 2 and all(len(values) == 3 for values in grids.values())
    assert all(r["manifest_sha256"] and r["inventory_sha256"] for rows in grids.values() for r in rows)
    with pytest.raises(FileExistsError):
        collect_control(tmp_path, name)


def test_factorial_studies(tmp_path):
    """Check all eight native EF-08 inputs, their contrasts and shared draws.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Fresh destinations for study preflight.
    """
    folder = EXAMPLE / "fivemile/factorial"
    rows = _rows(folder / "contrasts.csv")
    expected = {f"L{a}P{b}E{c}" for a, b, c in product((0, 1), repeat=3)}
    assert len(rows) == 8 and {row["case"] for row in rows} == expected
    reference = yaml.safe_load((EXAMPLE / "science/decisions/formulation_combined.yaml").read_bytes())
    uncertainty = reference.pop("pathway_uncertainty")
    template = yaml.safe_load((EXAMPLE / "science/decisions/evaluation_combined.yaml").read_bytes())
    common = {}
    for row in rows:
        name = row["case"]
        bits = [int(row["variable_" + key]) for key in ("loads", "pathways", "susceptibility")]
        assert name == "L{}P{}E{}".format(*bits)
        signs = dict(zip("LPE", (2 * b - 1 for b in bits)))
        for term in ("L", "P", "E", "LP", "LE", "PE", "LPE"):
            assert int(row[term]) == prod(signs[letter] for letter in term)
        path = folder / f"study_{name}.yaml"
        _, _, plan, _, _ = prepare_study(path, tmp_path / name)
        for key in ("strategies", "replication_seeds", "independent_replications"):
            assert plan[key] == common.setdefault(key, plan[key])
        assert plan["independent_replications"]["redraw_crossed_seed"] == "landscape_seed"
        assert len(plan["independent_replications"]["comparisons"]) == 3
        assert len(plan["replication_seeds"]) == 2
        evaluation = yaml.safe_load(Path(plan["evaluation"]).read_bytes())
        assert evaluation == dict(template, input_files=dict(model_config=f"formulation_{name}.yaml"))
        model = yaml.safe_load((folder / evaluation["input_files"]["model_config"]).read_bytes())
        load, pathway, exposure = bits
        control = "variable" if exposure else "half"
        rule = yaml.safe_load((EXAMPLE / f"science/controls/formulation_{control}.yaml").read_bytes())["bmp_exposure"]
        expected_model = dict(reference, bmp_exposure=rule)
        if not load:
            expected_model["parcels"] = "../../science/controls/parcels_fixed.gpkg"
        if pathway:
            expected_model["pathway_uncertainty"] = uncertainty
        assert model == expected_model

    # A separate cap at each per-acre payment should stop at exactly the
    # same whole field. Check the physical prefix despite rounding to cents.
    rates = {r["cps"]: float(r["value"]) for r in _rows(EXAMPLE / "equal_budget/payments.csv")}
    orders = {}
    for entry in common["strategies"]:
        source = Path(entry["strategy"])
        config = resolve_strategy(yaml.safe_load(source.read_bytes()), source.parent)
        code = entry["name"].split("_")[-1]
        assert config["budget_usd"] == pytest.approx(1400 * rates[code])
        for block in common["replication_seeds"]:
            seed = block["strategy_base_seeds"][entry["name"]]
            capped = BMPStrategy(dict(config, base_seed=seed))
            full = BMPStrategy(dict({k: v for k, v in config.items() if k != "budget_usd"}, base_seed=seed))
            for rid in (1, 2):
                draw = capped.worker_seed(rid)
                placements = capped.generate(rid, draw)["placements"]
                order = full.generate(rid, draw)["placements"]
                n = len(placements)
                assert 0 < n < 309 and placements == order[:n]
                assert {p["cps"] for p in placements} == {int(code)}
                ids = [p["pid"] for p in placements]
                assert ids == orders.setdefault((block["index"], rid), ids)
                hectares = math.fsum(p["design"]["cost_quantity_ha"] for p in placements)
                assert hectares <= 1400 * .40468564224 < hectares + order[n]["design"]["cost_quantity_ha"]
