"""Check the one-factor 590 payment experiment, paired differences and review integrity."""

from itertools import product
import json

import numpy as np
import pandas as pd
import pytest

from scripts import east_fork_cost_comparison as costs
from scripts.east_fork_decision_inputs import CASES
from scripts.east_fork_decisions import run
from scripts.east_fork_landscape import ACRE_HA
from scripts.east_fork_nutrient_prices import _direction, nutrient_cases, tp_contrasts
from scripts.east_fork_pilot_plans import Design
from scripts.test_east_fork_decisions import fields


def test_nutrient_rates():
    """Hold the other practices, budget and 590 gross benchmark fixed even at the highest price."""
    cases = nutrient_cases(1234.56)
    rates = [item["pricing"]["rates"] for item in cases.values()]
    assert [r["590"]["public_usd_ac"] for r in rates] == [25.22, 28., 28.64, 29., 264227 / 8260.8, 33.14]
    assert all(item["budget_usd"] == 1234.56 and item["gross_factor"] == 1. for item in cases.values())
    assert rates[4]["590"]["public_usd_ac"] != round(264227 / 8260.8, 2)
    for r in rates:
        assert r["329"] == rates[0]["329"] and r["340"] == rates[0]["340"]
        assert r["590"]["scenario"] == 370 and r["590"]["resource_usd_ac"] == 32.07
        assert r["590"]["public_usd_ha"] == r["590"]["public_usd_ac"] / ACRE_HA
    assert rates[-1]["590"]["payment_override"]["s46_pages"] == {"Brown": "640", "Clermont": "1115"}


def test_paired_block_errors():
    """Shared variation cancels in the price effect even with repeated inventories and reused plans."""
    design = Design(inventories=2, landscapes=1, parameters=1, replicates=1)
    county, other = "county_standard", "price_2800"
    cases = {name: nutrient_cases(87990)[name] for name in (county, other)}
    accounts, records = [], []
    for block, inventory, code in product((1, 2), (1, 2), (329, 590)):
        fields = dict(block=block, inventory=inventory, rule="uniform", limit="budget", cps=code)
        for price in cases:
            if code == 329 and price == other:
                accounts.append(dict(**fields, price_case=price, experiment="reenroll", physical_sha256=county))
                continue
            plan = dict(**fields, physical_sha256=price)
            accounts.append(dict(**plan, price_case=price, experiment="reenroll"))
            if price == county:
                accounts.append(dict(**plan, price_case=price, experiment="same_treatment"))
            gap = {county: [10., 20.], other: [8., 16.]}[price][block - 1]
            for case in CASES:
                records.append(dict(**plan, case=case, landscape_id=1, response_id=1, replicate_id=1,
                                    pollutant="TP", avoided_kg_yr=inventory + (gap if code == 590 else 0.)))
    ledger = pd.DataFrame(accounts)
    data = pd.DataFrame(records).sample(frac=1, random_state=48)
    table, blocks = tp_contrasts(ledger, data, cases, design)
    row = table.query("case == 'susceptible' and price_case == 'price_2800'").iloc[0]
    assert row.blocks == 2 and row.draws == 4 and row.gap_kg_yr == 12.
    assert row.mcse_kg_yr == pytest.approx(4.) and row.change_kg_yr == -3.
    assert row.change_mcse_kg_yr == pytest.approx(1.)
    assert row.direction == "favors_590"
    assert list(blocks.query("case == 'clustered' and price_case == 'price_2800'").change_kg_yr) == [-2., -4.]
    with pytest.raises(ValueError, match="Incomplete"):
        tp_contrasts(ledger, data.iloc[:-1], cases, design)
    assert _direction(30.77, 39.57, pd.Series([30., 31.54])) == "unresolved"
    assert _direction(-20., np.nan, pd.Series([-20.])) == "unresolved"
    assert _direction(-20., 1., pd.Series([-19., -21.])) == "favors_329"


def test_nutrient_workflow(tmp_path, fields):
    """Run the packaged annual evaluator only when new whole-field prefixes require it.

    Parameters
    ----------
    tmp_path : pathlib.Path
        New study and comparison directories.
    fields : fixture
        Three one-hectare fields with known price cutoffs.
    """
    spec = Design(public_budget_usd=130., area_limit_acres=3., inventories=1, landscapes=1, parameters=1, replicates=1)
    source, out = tmp_path / "review", tmp_path / "prices"
    run(source, spec, blocks=1)
    costs.run(out, source=source, nutrient_prices=True)
    costs.verify(out)
    assert not (out / "county_standard").exists()
    # At $25.22/ac two hectares fit. All five higher prices buy just one.
    assert len(list(out.rglob("study_manifest.json"))) == 4
    accounts = pd.read_csv(out / "accounting.csv")
    assert len(accounts) == 72
    rebuilt = accounts.query("experiment == 'reenroll' and limit == 'budget' and cps == 590")
    assert rebuilt["count"].tolist() == [2, 1, 1, 1, 1, 1]
    assert rebuilt.evaluation_source.tolist() == ["source"] + ["price_2800"] * 5
    assert rebuilt.overrun_usd.eq(0).all()
    table = pd.read_csv(out / "tp_contrasts.csv")
    assert len(table) == 7 * 4 and set(table.case) == set(CASES)
    assert table.mcse_kg_yr.isna().all() and table.direction.eq("unresolved").all()
    assert table.query("price_case == 'county_standard'").change_kg_yr.eq(0).all()
    assert table.query("price_case == 'nutrient_369'").change_kg_yr.ne(0).any()
    assert len(pd.read_csv(out / "price_screen.csv.gz")) == 793 * 3
    meta = json.loads((out / "manifest.json").read_text())
    assert meta["experiment"] == "nutrient_prices" and meta["cost_format"] == 2
    (out / "tp_block_contrasts.csv").write_text("changed")
    with pytest.raises(ValueError, match="tp_block_contrasts"):
        costs.verify(out)
