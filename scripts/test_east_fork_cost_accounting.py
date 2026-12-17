"""Guard whole-field pricing, independent constraints and physical plan identities."""

from copy import deepcopy

import pytest

from scripts.east_fork_cost_accounting import account, physical_record, price_cases
from scripts.east_fork_landscape import ACRE_HA


def test_repricing_and_prefix_integrity():
    """Keep all placement and connection metadata when comparing costs."""
    inv = dict(landscape_sha256="domain", total_cost_usd=62.85, stop_reason="budget_limit",
               placements=[dict(pid="11", cps=340, placement_id=1, cost_usd=62.85,
                                design=dict(cost_quantity_ha=ACRE_HA, treated=[dict(pid="11", fraction=1.)]))])
    key = (1, "uniform", "budget", 340, 1)
    old = {key: (inv, "booked", "physical")}
    cases = price_cases(63.)
    fixed = account(old, old, "county_standard", cases["county_standard"], "same_treatment", 1400.).iloc[0]
    assert (fixed.public_usd, fixed.gross_usd, fixed.overrun_usd, fixed.unspent_usd) == (65.91, 83.80, 2.91, 0.)
    changed = deepcopy(inv)
    changed["total_cost_usd"] = changed["placements"][0]["cost_usd"] = 65.91
    assert physical_record(changed) == physical_record(inv)
    newer = {key: (changed, "new price", "physical")}
    with pytest.raises(ValueError, match="cap"):
        account(newer, old, "county_standard", cases["county_standard"], "reenroll", 1400.)
    for item in ("landscape", "fraction", "quantity"):
        other = deepcopy(changed)
        design = other["placements"][0]["design"]
        if item == "landscape":
            other["landscape_sha256"] = "different network"
        elif item == "fraction":
            design["treated"][0]["fraction"] = .9
        else:
            design["cost_quantity_ha"] += .1
        assert physical_record(other) != physical_record(inv)
        data = {key: (other, "changed", "different")}
        for mode in ("same_treatment", "reenroll"):
            with pytest.raises(ValueError, match="treatment, landscape"):
                account(data, old, "coverage_target", cases["coverage_target"], mode, 1400.)
    assert inv["placements"][0]["cost_usd"] == 62.85


def test_policy_cases():
    """Distinguish cap changes, subsidy sensitivities and gross-only stress."""
    prices = price_cases(87990.)
    assert prices["coverage_target"]["budget_usd"] == 92274.
    assert all(item["budget_usd"] == 87990. for k, item in prices.items() if k != "coverage_target")
    assert prices["gross_stress"]["gross_factor"] == 1.1
    assert prices["gross_stress"]["pricing"] == prices["county_standard"]["pricing"]
    altered = prices["nutrient_369"]["pricing"]["rates"]
    county = prices["county_standard"]["pricing"]["rates"]
    assert all(altered[k] == county[k] for k in ("329", "340"))
    assert altered["590"]["public_usd_ac"] == 33.14
    assert altered["590"]["resource_usd_ac"] == county["590"]["resource_usd_ac"] == 32.07
