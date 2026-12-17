"""Exercise the 24-program county comparison on a small, independently priced cohort."""

import json

import pandas as pd
import pytest

from scripts import east_fork_cost_comparison as costs
from scripts import east_fork_cost_report as report
from scripts.east_fork_decisions import run
from scripts.east_fork_pilot_plans import Design, RULES
from scripts.east_fork_programs import program_blocks, program_cases, program_summary
from scripts.test_east_fork_decisions import fields


def test_price_selection(tmp_path):
    """Keep only the county case and two one-factor price sensitivities.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Unused destination for the rejected mode combination.
    """
    cases = program_cases(142.37)
    assert list(cases) == ["county_standard", "price_2864", "nutrient_369"]
    for case, payment in zip(cases.values(), (25.22, 28.64, 33.14), strict=True):
        rates = case["pricing"]["rates"]
        assert case["budget_usd"] == 142.37 and case["gross_factor"] == 1.
        assert [rates[str(k)]["public_usd_ac"] for k in (329, 340, 590)] == [18.15, 65.91, payment]
        assert rates["590"]["resource_usd_ac"] == 32.07 and rates["590"]["scenario"] == 370
    with pytest.raises(ValueError, match="six-program"):
        costs.run(tmp_path / "conflict", all_programs=True, nutrient_prices=True)
    assert not (tmp_path / "conflict").exists()


def test_six_to_twenty_four(tmp_path, fields):
    """Recover all queues from six saved programs and check the new annual treatments.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Isolated decision review and output directories.
    fields : fixture
        Three one-hectare fields with distinct mapped tile coverage.
    """
    design = Design(seed=12701, payment_schedule="statewide_standard", inventories=1,
                    landscapes=1, parameters=1, replicates=1, public_budget_usd=130., area_limit_acres=3.)
    source = tmp_path / "six"
    run(source, design, blocks=1)
    marker = (source / "manifest.json").read_bytes()
    plans, output = tmp_path / "plans", tmp_path / "programs"
    costs.run(plans, source=source, plans_only=True, all_programs=True)
    costs.verify(plans)
    assert not (plans / "program_blocks.csv").exists() and not (plans / "reductions.csv").exists()
    assert pd.read_csv(plans / "annual.csv.gz").empty and not list(plans.rglob("study_manifest.json"))
    costs.run(output, source=source, all_programs=True)
    costs.verify(output)
    assert (source / "manifest.json").read_bytes() == marker
    for key in ("offers.csv.gz", "summary.csv", "programs.csv", "crossings.csv", "price_screen.csv.gz"):
        assert (output / key).read_bytes() == (plans / key).read_bytes()
    meta = json.loads((output / "manifest.json").read_text(encoding="utf-8"))
    assert meta["cost_format"] == 3 and meta["reference_case"] == "county_standard"
    assert meta["all_strategies"] and not meta["source_all_strategies"]
    assert meta["source_design"]["payment_schedule"] == "statewide_standard"
    assert meta["design"]["payment_schedule"] == "county_standard"
    summary = pd.read_csv(output / "programs.csv")
    assert len(summary) == 72 and summary.plans.eq(1).all()
    stops = ["exhausted_eligible", "stopped_at_area", "stopped_at_budget"]
    assert summary[stops].sum(axis=1).eq(1).all()
    data = pd.read_csv(output / "accounting.csv", keep_default_na=False)
    assert len(data) == 144
    fresh = data[data.experiment == "reenroll"]
    offers = pd.read_csv(output / "offers.csv.gz", keep_default_na=False, dtype=str).set_index("rule")
    for rule in RULES:
        p = fresh[fresh.rule == rule]
        assert set(p.loc[p.limit == "prior", "cps"]) == {329, 340}
        for prior in p[p.limit == "prior"].itertuples():
            allowed = set(offers.at[rule, f"available_{prior.cps}_pids"].split())
            # Prior-use eligibility is set before selection. It can change the draw order.
            ids = prior.ordered_pids.split()
            assert set(ids) <= allowed and len(set(ids)) == prior.count
            assert prior.count == min(len(allowed), 2 if prior.cps == 329 else 0)
        assert p.loc[p.limit == "matched", "ordered_pids"].nunique() == 1
        # Both higher rates fit one field. The second can reuse its evaluation.
        nutrient = p[(p.limit == "budget") & (p.cps == 590)]
        assert nutrient["count"].tolist() == [2, 1, 1]
        assert nutrient.evaluation_source.tolist() == ["county_standard", "price_2864", "price_2864"]
        assert nutrient.inventory_sha256.nunique() == 3
        assert nutrient.evaluated_inventory_sha256.nunique() == 2
    assert len(list(output.rglob("study_manifest.json"))) == 8
    blocks = pd.read_csv(output / "program_blocks.csv")
    assert len(blocks) == 72 * 4 * 3 and blocks.draws.eq(1).all()
    assert blocks.loc[(blocks.limit != "budget") | (blocks.cps != 590), "change_from_county_kg_yr"].eq(0).all()
    accounts = pd.read_csv(output / "accounting.csv")
    with pytest.raises(ValueError, match="24-program"):
        program_summary(accounts.iloc[1:], meta["cases"], 1, 1)
    annual = pd.read_csv(output / "annual.csv.gz", dtype=dict.fromkeys(costs.SEEDS, str))
    with pytest.raises(ValueError, match="Incomplete|balanced|Missing"):
        program_blocks(accounts, annual.iloc[1:], design, 1)
    # A reused annual result must still use the new program's booked payment.
    published = tmp_path / "published"
    report.run(published, output)
    report.verify(published)
    results = pd.read_csv(published / "cost_effectiveness.csv")
    assert len(results) == 864 and results.mcse_kg_yr.isna().all()
    assert results.mean_net_farm_usd.isna().all() and results.net_farm_usd_kg.isna().all()
    pair = results.query("cps == 590 and price_case != 'county_standard' and rule == 'uniform' "
                         "and case == 'susceptible' and pollutant == 'TP' and limit == 'budget'")
    assert pair.mean_public_usd.nunique() == 2 and pair.mean_avoided_kg_yr.nunique() == 1
    assert pair.mean_gross_usd.nunique() == 1 and pair.mean_fixed_overrun_usd.gt(0).all()
    assert pd.read_csv(published / "validation.csv").empty
    assert (published / "report.pdf").read_bytes().startswith(b"%PDF")
    assert "practice_gaps.csv" in (published / "index.html").read_text(encoding="utf-8")
    with pytest.raises(FileExistsError):
        report.run(published, output)
    with pytest.raises(ValueError, match="outside"):
        report.run(output / "nested", output)
    with pytest.raises(ValueError, match="annual results"):
        report.run(tmp_path / "invalid", plans)
    (published / "cost_effectiveness.csv").write_bytes(b"edited")
    with pytest.raises(ValueError, match="changed"):
        report.verify(published)
    meta["blocks"] = 2
    (output / "manifest.json").write_text(json.dumps(meta), encoding="utf-8")
    with pytest.raises(ValueError, match="24-program"):
        costs.verify(output)
    meta["blocks"] = 1
    (output / "manifest.json").write_text(json.dumps(meta), encoding="utf-8")
    (output / "program_blocks.csv").write_bytes(b"edited")
    with pytest.raises(ValueError, match="program_blocks"):
        costs.verify(output)
