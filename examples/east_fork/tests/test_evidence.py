"""Trace the East Fork evidence tables to study inputs, boundaries and denominators."""

from collections import defaultdict
import csv
from hashlib import sha256
from math import sqrt
from pathlib import Path
from statistics import mean, stdev

import pytest
import yaml

from basin_bmp_sim.common.money import placement_cents, usd_cents
from basin_bmp_sim.common.random_streams import experiment_evaluation_seed
from basin_bmp_sim.config.replications import replication_seeds

ROOT = Path(__file__).resolve().parents[1]
EMPIRICAL = ROOT / "empirical"


def rows(path):
    """Read an evidence table without coercing identifiers or missing values.

    Parameters
    ----------
    path : pathlib.Path
        CSV file including a header.

    Returns
    -------
    list of dict
        Records with text values.
    """
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def study_inputs(keys):
    """Resolve checked outputs through the run guide's catalog.

    Parameters
    ----------
    keys : set of str
        Catalog keys represented in the evidence tables.

    Yields
    ------
    tuple
        Output folder name and parsed study and evaluation inputs.
    """
    for row in rows(ROOT / "studies.csv"):
        if row["key"] not in keys:
            continue
        path = ROOT.parents[1] / row["study"]
        study = yaml.safe_load(path.read_bytes())
        evaluation = yaml.safe_load((path.parent / study["evaluation"]).read_bytes())
        yield Path(row["output"]).name, study, evaluation


def test_results_identify_real_studies_locations_and_targets():
    """Check saved locations and distinguish a zero threshold from a missing target."""
    pairs = rows(EMPIRICAL / "boundaries/endpoints.csv")
    summary = rows(EMPIRICAL / "results/sensitivity.csv")
    keys = {r["study_output"] for r in pairs + summary}
    catalog = {key: (study, evaluation) for key, study, evaluation in study_inputs(keys)}
    assert set(catalog) == keys
    observed = {(r["study_output"], r["location"]) for r in pairs}
    assert len(observed) == len(pairs)
    assert {r["key"] for r in rows(ROOT / "studies.csv") if r["role"] == "core"} <= {
        key for key, _ in observed
    }
    for key in {key for key, _ in observed}:
        _, evaluation = catalog[key]
        locations = {loc for metric in evaluation["metrics"] for loc in metric["location_ids"]}
        assert locations == {loc for study, loc in observed if study == key}
    for row in pairs:
        study, evaluation = catalog[row["study_output"]]
        target = {t["metric"]: -t["threshold"] for t in evaluation.get("targets", [])
                  if t["location"] == row["location"]}
        for pol in ("TN", "TP", "TSS"):
            value = row[f"{pol.lower()}_avoided_kg_yr"]
            assert target.get(f"{pol}_export") == (float(value) if value else None)
        budget = row["budget_usd"]
        assert study["analysis"].get("budget_usd") == (float(budget) if budget else None)
        assert row["comparable_to_au_1102"] == "no"

    assert len({(r["study_output"], r["strategy"], r["location"]) for r in summary}) == len(summary) == 24
    for row in summary:
        study, evaluation = catalog[row["study_output"]]
        assert row["strategy"] in {s["name"] for s in study["strategies"]}
        for metric in evaluation["metrics"]:
            assert row["location"] in metric["location_ids"]
            pol = metric["name"].removesuffix("_export")
            before, after, change = (float(row[f"{pol}_{part}_kg_yr"])
                                     for part in ("baseline", "scenario", "change"))
            assert after - before == pytest.approx(change, abs=2e-7)


def test_two_target_and_three_target_counts():
    """A shared physical record can have two different decision predicates."""
    paired = rows(EMPIRICAL / "fivemile/paired_evaluations.csv")
    saved = rows(EMPIRICAL / "results/enrollment.csv")
    assert len({(r["cps"], r["inventory"], r["parameter_set"], r["replicate"])
                for r in paired}) == len(paired) == 48
    for row in paired:
        assert row["inventory_matches_monitoring"] == "1"
        assert float(row["all_crops_max_abs_error_kg_yr"]) < 1e-7
        assert float(row["band_sum_max_abs_error_kg_yr"]) < 1e-7
    for run, label in (("fivemile", "reference"), ("price", "reenrolled")):
        for plan in (p for p in saved if p["run"] == run):
            group = [r for r in paired if (r["cps"], r["inventory"]) == (plan["cps"], plan["inventory"])]
            assert len(group) == int(plan["evaluations"]) == 8
            hits = [r for r in group if float(r[f"TN_{label}_kg_yr"]) >= 2000
                    and float(r[f"TP_{label}_kg_yr"]) >= 100]
            assert len(hits) == int(plan["joint_TN_TP_hits"])
            if run == "fivemile" and plan["cps"] == "590":
                assert len(hits) == 8
                assert all(float(r["TSS_reference_kg_yr"]) < 40000 for r in hits)


def test_wetland_input_files_and_mass_basis():
    """Reconcile cell exposure and removal with their respective inlet masses."""
    folder = EMPIRICAL / "response"
    removed = {r["quantity"]: r for r in rows(folder / "cell_balance.csv") if r["period"] == "all"}
    lookup = {(r["pollutant"], r["pathway"]): r for r in rows(folder / "basis.csv")
              if r["cps"] == "656" and r["coefficient_denominator"] == "contacted pathway mass"}
    for case in ("cell", "cell_mass"):
        path = folder / f"formulation_{case}.yaml"
        config = yaml.safe_load(path.read_bytes())
        table = folder / config["bmp_efficiency"]
        coefficients = {(r["pollutant"], r["pathway"]): float(r["value"]) for r in rows(table)}
        rules = {(r["pollutant"], r["pathway"]): r for r in config["bmp_exposure"]}
        assert rules.keys() == lookup.keys()
        for key, rule in rules.items():
            assert path.name in lookup[key]["exposure"].split()
            assert table.name in lookup[key]["weak_change"].split()
            if case == "cell_mass":
                data = removed[key[0]]
                incoming, contacted, outgoing = (float(data[k]) for k in ("system_in_kg", "cell_in_kg", "cell_out_kg"))
                share = float(data["eligible_route_mass_share"])
                assert share * rule["fraction"] == pytest.approx(contacted / incoming)
                assert coefficients[key] == pytest.approx(1 - outgoing / contacted)


def test_historical_obligations_and_placement_rounding():
    """Count repeated TMDL records once and charge each placement to cents."""
    folder = EMPIRICAL / "fivemile"
    windows = rows(folder / "obligation_windows.csv")
    rates = {r["cps"]: float(r["value"]) for r in rows(folder / "obligation_rates.csv")}
    prices = {r["cps"]: r for r in rows(folder / "price_basis.csv")}
    for cps in ("340", "590"):
        draft, final = sorted((r for r in windows if r["cps"] == cps and r["window_label"] == "FY2018-23"),
                              key=lambda r: r["table"])
        assert (draft["disposition"], final["disposition"]) == ("duplicate_of_final", "sensitivity_only")
        for field in ("obligated_usd", "reported_ac"):
            assert draft[field] == final[field] == prices[cps]["table30_" + field]
        assert rates[cps] == round(float(final["obligated_usd"]) / float(final["reported_ac"]), 8)
    membership = rows(folder / "membership.csv")
    for plan in rows(folder / "fixed_inventories.csv"):
        cps = plan["cps"]
        flag = f"cps{cps}_inv{plan['inventory_id']}"
        areas = [float(r["crop_ha"]) for r in membership if r[flag] == "1"]
        assert len(areas) == int(plan["crop_units"])

        def cents(rate):
            """Price the booked fields at a common rate.

            Parameters
            ----------
            rate : str or float
                Rate in USD per acre.

            Returns
            -------
            int
                Sum of rounded charges in cents.
            """
            return sum(placement_cents([(float(rate) / 0.40468564224, area)]) for area in areas)

        assert cents(prices[cps]["fy2025_county_usd_ac"]) == usd_cents(float(plan["payment_usd"]))
        assert cents(prices[cps]["fy2025_gross_usd_ac"]) == usd_cents(float(plan["gross_benchmark_usd"]))
        if cps != "329":
            charge = cents(rates[cps])
            assert charge == usd_cents(float(plan["obligation_scenario_usd"]))
            assert 8799000 - charge == usd_cents(float(plan["obligation_balance_usd"]))


def test_reuse_uniform_reference_without_changing_design():
    """The weak-response contrast reuses two of the five EF-10 programs."""
    base = ROOT / "fivemile/attainment/study_uniform.yaml"
    weak = EMPIRICAL / "cases/block_weak.yaml"
    reference = yaml.safe_load(base.read_bytes())
    alternative = yaml.safe_load(weak.read_bytes())
    assert alternative["strategies"] == [s for s in reference["strategies"]
                                         if s["name"] in {"uniform_340", "uniform_590_2522"}]
    # Both studies are two levels below the example root. Check paths as well as seeds.
    assert alternative["strategy_defaults"] == reference["strategy_defaults"]
    for key in ("count", "redraw_crossed_seed"):
        assert alternative["independent_replications"][key] == reference["independent_replications"][key]
    control = yaml.safe_load((base.parent / reference["evaluation"]).read_bytes())
    changed = yaml.safe_load((weak.parent / alternative["evaluation"]).read_bytes())
    original_path = (base.parent / reference["evaluation"]).parent / control.pop("input_files")["model_config"]
    weak_path = (weak.parent / alternative["evaluation"]).parent / changed.pop("input_files")["model_config"]
    assert control == changed
    original_config = yaml.safe_load(original_path.read_bytes())
    weak_config = yaml.safe_load(weak_path.read_bytes())
    for key in ("domain", "parcels", "outlets"):
        assert (original_path.parent / original_config.pop(key)).resolve() == (
            weak_path.parent / weak_config.pop(key)).resolve()
    coeffs = rows(original_path.parent / original_config.pop("bmp_efficiency"))
    altered = rows(weak_path.parent / weak_config.pop("bmp_efficiency"))
    assert original_config == weak_config
    differences = [(a, b) for a, b in zip(coeffs, altered, strict=True) if a != b]
    [(a, b)] = differences
    assert (a["cps"], a["pollutant"], a["pathway"]) == ("340", "TP", "shallow subsurface")
    assert b == dict(a, min="-0.2", max="0.2")


def test_paired_response_reductions_and_precision():
    """Recover signed TP contrasts and their MCSE from independent block means."""
    raw = rows(EMPIRICAL / "response/paired_draws.csv")
    assert len({(r["study"], r["block"], r["inventory"], r["parameter_set"], r["replicate"])
                for r in raw}) == len(raw) == 160
    saved = {(r["study"], r["row"]): r for r in rows(EMPIRICAL / "response/paired_blocks.csv")}
    for study, path in (("EF-08", ROOT / "fivemile/factorial/study_L1P1E1.yaml"),
                        ("EF-10", ROOT / "fivemile/attainment/study_uniform.yaml")):
        config = yaml.safe_load(path.read_bytes())
        setting = config["independent_replications"]
        count = setting["count"]
        evaluation = yaml.safe_load((path.parent / config["evaluation"]).read_bytes())
        shifts = []
        for block in map(str, range(1, count + 1)):
            selected = [r for r in raw if r["study"] == study and r["block"] == block]
            assert len(selected) == 16
            seed = replication_seeds(evaluation, {}, setting, int(block))["evaluation_base_seed"]
            for r in selected:
                assert int(r["evaluation_seed"]) == experiment_evaluation_seed(
                    seed, int(r["parameter_set"]), int(r["inventory"]), int(r["replicate"]))
            result = saved[study, block]
            shift = mean(float(r["weak_tp_340"]) - float(r["reference_tp_340"]) for r in selected)
            assert shift == pytest.approx(float(result["shift_tp_340"]), abs=1e-7)
            shifts.append(shift)
            for label, field in (("ref", "reference_tp_340"), ("weak", "weak_tp_340")):
                cells = defaultdict(list)
                for r in selected:
                    cells[r["inventory"], r["parameter_set"]].append((float(r["tn_340"]), float(r[field])))
                hits = []
                for cell in cells.values():
                    tn, tp = zip(*cell)
                    hits.append(mean(tn) >= 2000 and mean(tp) >= 100)
                assert mean(hits) == pytest.approx(float(result[f"mean_joint_{label}_340"]))
        assert mean(shifts) == pytest.approx(float(saved[study, "mean"]["shift_tp_340"]), abs=1e-7)
        assert stdev(shifts) / sqrt(count) == pytest.approx(float(saved[study, "mcse"]["shift_tp_340"]), abs=1e-7)


def test_external_archives_and_data_sources():
    """Keep the provenance of non-distributed files distinct from runnable study assets."""
    entries = rows(EMPIRICAL / "sources.csv")
    external = {r["id"] for r in entries if r["availability"] == "external archive"}
    assert external == {"R07", "R08", "R10"}
    guide = (EMPIRICAL / "readme.md").read_text(encoding="utf-8")
    for source in entries:
        assert len(bytes.fromhex(source["sha256"])) == 32
        if source["availability"] == "bundled":
            data = (EMPIRICAL / source["locator"]).read_bytes()
            assert len(data) == int(source["bytes"])
            assert sha256(data).hexdigest() == source["sha256"]
        elif source["id"] in external:
            assert f'| {source["id"]} ·' in guide
            assert source["locator"].endswith(".zip")
        else:
            assert source["locator"].startswith("https://")
