"""Check the Fivemile load, pathway and susceptibility controls as ordinary studies."""

from math import fsum
from pathlib import Path
import shutil
from statistics import pvariance

import pytest
import yaml

from basin_bmp_sim.execution.study import run_study
from basin_bmp_sim.outputs.retained_evaluations import load_retained_stream_results


ROOT = Path(__file__).resolve().parents[1] / "examples" / "east_fork"
CASES = ("fixed", "loads", "paths_uniform", "paths_narrow", "paths_wide",
         "neighborhood", "regional", "half", "variable")
SEEDS = (3019046082531258832, 2162975070881864884)


def test_native_scientific_controls(tmp_path):
    """Replay the common nutrient management plan across nine portable controls.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Temporary input copies and separate completed study directories.
    """
    for relative in ("equal_budget", "science/strategies", "science/controls"):
        shutil.copytree(ROOT / relative, tmp_path / relative)
    folder = tmp_path / "science" / "controls"
    records, inventories = {}, {}
    for case in CASES:
        source = folder / f"study_{case}.yaml"
        study = yaml.safe_load(source.read_bytes())
        strategies = {s["name"]: s for s in study["strategies"]}
        # Exercise the full fixed study once. Only the shared 590 plan is
        # needed to isolate each subsequent change in scientific assumptions.
        name = "uniform_matched_590"
        if case == "fixed":
            assert set(strategies) == {"uniform_matched_329", "uniform_matched_340", name,
                                       "area_budget_340", "drainage_budget_340"}
            reference = strategies
        else:
            assert strategies == ({name: reference[name]} if case in ("half", "variable") else reference)
            study["strategies"] = [strategies[name]]
            source.write_text(yaml.safe_dump(study), encoding="utf-8")
        out = tmp_path / "runs" / case
        run_study(source, out)
        run = load_retained_stream_results(out / "runs" / name)
        assert run.inventory_ids == (1,)
        inventories[case] = run.inventories[1]
        records[case] = run.records
        seeds = (None,) if case == "fixed" else SEEDS
        for record, seed in zip(run.records, seeds, strict=True):
            background = record["diagnostics"]["tables"]["background_pathways"]
            assert {r["landscape_seed"] for r in background} == {seed}
            assert len({r["pid"] for r in background}) == 309

    assert all(inventory == inventories["fixed"] for inventory in inventories.values())
    order = [p["pid"] for p in inventories["fixed"]["placements"]]
    assert len(order) == len(set(order)) == 46
    for code in (329, 340):
        other = load_retained_stream_results(tmp_path / f"runs/fixed/runs/uniform_matched_{code}")
        assert [p["pid"] for p in other.inventories[1]["placements"]] == order

    for index in range(len(SEEDS)):
        draws = {case: rows[0 if case == "fixed" else index] for case, rows in records.items()}
        tables = {case: r["diagnostics"]["tables"] for case, r in draws.items()}
        rates = {case: {r["pid"]: r["baseline_load_rate_TP_kg_ha_yr"] for r in t["parcels"]}
                 for case, t in tables.items()}
        assert rates["fixed"] == pytest.approx(dict.fromkeys(rates["fixed"], 1.3))
        assert rates["paths_uniform"] == pytest.approx(rates["fixed"])
        assert len(set(rates["regional"].values())) == 1
        assert 1 < len(set(rates["neighborhood"].values())) < len(set(rates["loads"].values()))
        for case in ("paths_narrow", "paths_wide", "half", "variable"):
            assert rates[case] == pytest.approx(rates["loads"])
            assert draws[case]["values"]["TSS_export"] == draws["loads"]["values"]["TSS_export"]

        shares = {case: {r["pid"]: r["mass_fraction"] for r in t["background_pathways"]
                         if r["pollutant"] == "TP" and r["pathway"] == "surface"}
                  for case, t in tables.items()}
        assert shares["paths_uniform"] == pytest.approx(shares["paths_wide"])
        assert pvariance(shares["paths_wide"].values()) > pvariance(shares["paths_narrow"].values()) > 0

        for case in ("half", "variable"):
            assert tables[case]["background_pathways"] == tables["loads"]["background_pathways"]
            assert draws[case]["values"]["TN_export"] == draws["loads"]["values"]["TN_export"]
            rows = tables[case]["bmp_exposure"]
            assert [r["host_pid"] for r in rows] == order
            assert {(r["pollutant"], r["pathway"], r["basis"]) for r in rows} == {
                ("TP", "shallow subsurface", "susceptible")}
            fractions = {r["fraction"] for r in rows}
            if case == "half":
                assert fractions == {.5}
            else:
                assert min(fractions) == 0 < max(fractions) < 1
            change = draws[case]["values"]["TP_export"]["1"]["change"]
            reference_change = draws["loads"]["values"]["TP_export"]["1"]["change"]
            assert change - reference_change == pytest.approx(.25 * fsum(r["unaffected_kg_yr"] for r in rows))
