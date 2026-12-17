"""Protect the distinction between a verified decision review and exported program tables."""

from dataclasses import asdict
import json

import numpy as np
import pandas as pd
import pytest

from scripts.east_fork_cost_accounting import PLAN
from scripts.east_fork_pilot_plans import Design
from scripts.east_fork_precision_inputs import load_programs
from scripts.east_fork_programs import program_blocks, program_cases, program_summary
from scripts.east_fork_review import _digest, _files, check_inputs
from scripts.test_east_fork_stability import _trials


def _checksums(root):
    """Write checksums for the synthetic extracted tables.

    Parameters
    ----------
    root : pathlib.Path
        Temporary archive root.
    """
    rates = root / "rates.json"
    files = [rates, *(root / "review").glob("*.csv*")]
    lines = [f"{_digest(path)}  {path.relative_to(root).as_posix()}\n" for path in files]
    (root / "SHA256SUMS.txt").write_text("".join(lines), encoding="utf-8")


def _export(tmp_path):
    """Write a complete, synthetic Cost 06a tables export.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Fresh directory for the source tables.

    Returns
    -------
    tuple
        Original design, pricing schedules and annual observations.
    """
    folder = tmp_path / "review"
    folder.mkdir()
    spec = Design(seed=742, inventories=2, landscapes=1, parameters=1, replicates=1,
                  public_budget_usd=30000., area_limit_acres=750.)
    cases = program_cases(spec.public_budget_usd)
    annual = _trials(full=True)
    annual["physical_sha256"] = annual.inventory_sha256
    annual["evaluation_source"] = "source"
    plans = annual.drop_duplicates(PLAN)[[*PLAN, "public_usd", "physical_sha256", "evaluation_source"]]
    matched = plans.limit.eq("matched")
    plans = plans.assign(evaluated_inventory_sha256=plans.physical_sha256,
                         budget_usd=np.where(matched, np.nan, spec.public_budget_usd),
                         area_limit_acres=np.where(matched, spec.area_limit_acres, np.nan),
                         overrun_usd=np.where(matched, np.nan, 0.),
                         unspent_usd=np.where(matched, np.nan, spec.public_budget_usd - plans.public_usd),
                         stop_reason=np.where(matched, "placement_limit", "budget_limit"),
                         count=1, acres=2., gross_usd=4000., benchmark_residual_usd=4000. - plans.public_usd,
                         changed_from_county=False, changed_treatment=False, acre_change_from_county=0.)
    ledger = pd.concat([plans.assign(price_case=name, experiment=mode)
                        for name in cases for mode in ("same_treatment", "reenroll")], ignore_index=True)
    ledger.to_csv(folder / "accounting.csv", index=False)
    annual.to_csv(folder / "annual.csv.gz", index=False)
    program_summary(ledger, cases, 2, 2).to_csv(folder / "programs.csv", index=False)
    program_blocks(ledger, annual, spec, 2).to_csv(folder / "program_blocks.csv", index=False)
    (tmp_path / "rates.json").write_text(json.dumps(cases), encoding="utf-8")
    _checksums(tmp_path)
    return spec, cases, annual


def test_checked_exports(tmp_path):
    """Recover identical grids with exact seeds without inventing a missing root.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Synthetic two-block review and its table export.
    """
    spec, cases, annual = _export(tmp_path)
    folder = tmp_path / "review"
    meta, accounts, records = load_programs(tmp_path)
    assert meta["source_kind"] == "tables" and meta["source_seed_policy"] is None
    assert meta["blocks"] == 2 and meta["design"] == dict(asdict(spec), seed=None)
    assert set(records.evaluation_seed) == {str(2**64 - i) for i in range(1, 5)}

    for name in ("summary.csv", "offers.csv.gz", "reductions.csv", "price_screen.csv.gz", "crossings.csv"):
        (folder / name).write_bytes(b"companion artifact")
    manifest = dict(cost_format=3, experiment="all_programs", plans_only=False, reference_case="county_standard",
                    source_seed_policy="archived-east-fork", all_strategies=True, cases=cases, blocks=2,
                    design=asdict(spec), source_design=asdict(spec), inputs=check_inputs(), results=_files(folder))
    index = folder / "manifest.json"
    index.write_text(json.dumps(manifest), encoding="utf-8")
    full, original, observations = load_programs(folder)
    assert full["source_kind"] == "review" and full["design"]["seed"] == spec.seed
    pd.testing.assert_frame_equal(records, observations)
    pd.testing.assert_frame_equal(accounts, original)
    index.unlink()

    annual.loc[0, "landscape_seed"] = "42"
    annual.to_csv(folder / "annual.csv.gz", index=False)
    with pytest.raises(ValueError, match="checksum"):
        load_programs(tmp_path)
    _checksums(tmp_path)
    with pytest.raises(ValueError, match="landscape_seed"):
        load_programs(tmp_path)


def test_incomplete_program_source(tmp_path):
    """Reject partial checksums and plans-only reviews.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Input folder with missing observations.
    """
    (tmp_path / "SHA256SUMS.txt").write_text("", encoding="utf-8")
    with pytest.raises(ValueError, match="Incomplete checksums"):
        load_programs(tmp_path)
    plans = dict(cost_format=3, experiment="all_programs", plans_only=True)
    (tmp_path / "manifest.json").write_text(json.dumps(plans), encoding="utf-8")
    with pytest.raises(ValueError, match="annual results"):
        load_programs(tmp_path)
