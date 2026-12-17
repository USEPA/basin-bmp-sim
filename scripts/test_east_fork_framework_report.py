"""Exercise the offline report with invented outcomes, including a negative reduction."""

from base64 import b64encode
from itertools import product

import geopandas as gpd
import pandas as pd
import pytest
from shapely.geometry import box

from scripts.east_fork_framework_report import CASES, LIMITS, POLLUTANTS, PRACTICES, RULES, STEPS, write_report


@pytest.fixture
def results():
    """Provide complete summary tables in an arbitrary row order.

    Returns
    -------
    tuple
        Synthetic Fivemile summaries and whole-host reductions.
    """
    summary = []
    for case, pol, rule, limit, cps in product(CASES, POLLUTANTS, RULES, LIMITS, PRACTICES):
        if limit == "prior" and cps == 590:
            continue
        maps = 1 if case == "fixed" else 3
        responses, replicates = (2, 2) if case == "stochastic" else (1, 1)
        parameters = maps * responses
        mean = -12.34 if case == "stochastic" and cps == 590 else float(cps)
        summary.append(dict(case=case, pollutant=pol, rule=rule, limit=limit, cps=cps,
                            mean=mean, p05=mean - 8, p50=mean, p95=mean + 12, crop_ha=120., public_usd=6123.45,
                            n=2 * parameters * replicates, inventories=2, landscapes=maps, responses=responses,
                            parameter_sets=parameters, replicates=replicates))
    models = [dict(case=case, pollutant=pol, cps=cps, reduction_kg_yr=9000.12)
              for case, pol, cps in product(STEPS, POLLUTANTS, PRACTICES)]
    return pd.DataFrame(summary[::-1]), pd.DataFrame(models[::-1])


def test_offline_review_uses_reported_values(tmp_path, results):
    """Keep each comparison accessible without a network or a second model run.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Isolated destination for the HTML and figure files.
    results : tuple
        Synthetic Fivemile and whole-host results.
    """
    pilot = tmp_path / "pilot"
    (pilot / "contact").mkdir(parents=True)
    fields = gpd.GeoDataFrame({"pid": [1, 2]}, crs=32617, geometry=[
        box(x, 4335522, x + 1000, 4336522) for x in (232085, 235085)])
    fields.to_file(pilot / "fields.gpkg", layer="fields", index=False)
    seeds = [2**64 - 1, 212, 123]
    pd.DataFrame([dict(pid=i, landscape_seed=seed, pollutant="TN", load_rate_kg_ha_yr=i, mass_kg_yr=100 * i)
                  for i, seed in product((1, 2), seeds)]).to_csv(pilot / "background_pathways.csv.gz", index=False)
    pd.DataFrame([dict(inventory=i, landscape_seed=seed, landscape_id=j, design_kg_yr=i,
                       exposed_kg_yr=i - 1, nominal_tp_avoided_kg_yr=2., half_tp_avoided_kg_yr=1.5,
                       susceptible_tp_avoided_kg_yr=1.2)
                  for i in (1, 2) for j, seed in enumerate(seeds, 1)]).to_csv(pilot / "susceptibility.csv", index=False)
    contact = pd.DataFrame([dict(landscape_seed=seed, case=case, fraction=.5, removed_kg_yr=4., residual_kg_yr=46.,
                                 exposed_kg_yr=10., design_kg_yr=20., bypassed_kg_yr=10., outside_design_kg_yr=30.)
                            for case, seed in product(("none", "full", "half", "beta", "mixture"), seeds)])
    contact.to_csv(pilot / "contact/contact.csv", index=False)
    (pilot / "load_contact").mkdir()
    pd.DataFrame([dict(case=case, landscape_seed=seed, removed_kg_yr=10.)
                  for case, seed in product(("independent", "high_bypass", "low_bypass"), seeds)]).to_csv(
                      pilot / "load_contact/load_contact.csv", index=False)
    pd.DataFrame([dict(case=case, rule=rule, inventory=i, landscape_seed=seed,
                       deep_fraction=.3, difference_kg_yr=1.)
                  for case, rule, i, seed in product(("loads", "paths_uniform", "paths_narrow", "paths_wide"),
                                                     RULES, (1, 2), seeds)]).to_csv(pilot / "tn_threshold.csv", index=False)
    pd.DataFrame([dict(case=case, pollutant="TN", left="drainage/budget/340", right="area/budget/340",
                       p05=-10., mean=1., p95=12.) for case in ("loads", "regional", "neighborhood")]).to_csv(
                           pilot / "paired.csv", index=False)
    write_report(tmp_path, *results)
    page = (tmp_path / "index.html").read_text(encoding="utf-8")
    assert page.count('data-choice="') == 27 * len(CASES)
    assert 'data-choice="loads/TP/area/matched"' in page
    assert 'data-choice="stochastic/TN/area/prior"' in page
    assert "<b>-12.34</b>" in page and "$6,123.45" in page
    assert "2 inventories × 3 maps × 2 response settings × 2" in page
    assert "33.3%" in page and 'href="pilot/contact/contact.csv"' in page
    assert "0 of 3 maps" in " ".join(page.split())
    assert "<script src" not in page and "S46" in page
    assert 'href="pilot/variance.csv"' in page
    assert 'href="decisions/index.html"' in page and 'href="decisions/pairs.csv"' in page
    assert 'href="wetland/index.html"' in page and 'href="wetland/benchmark/outcomes.csv"' in page
    folder = tmp_path / "figures"
    assert (folder / "east_fork.pdf").read_bytes().startswith(b"%PDF")
    for name in ("fixed", "fields", "loads", "stochastic", "exposure", "area", "models", "pathways", "dependence"):
        graphic = (folder / f"{name}.svg").read_bytes()
        assert b64encode(graphic).decode("ascii") in page
        assert b'\\n' not in graphic
    assert "9,000.12" in (folder / "models.svg").read_text(encoding="utf-8")
    contact.iloc[1:].to_csv(pilot / "contact/contact.csv", index=False)
    with pytest.raises(ValueError, match="Incomplete Fivemile waterway"):
        write_report(tmp_path, *results)


def test_rejects_inconsistent_tables_before_rendering(tmp_path, results):
    """Fail before producing any deliverables when records are lost or contradictory.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Directory that must remain empty after failed validation.
    results : tuple
        Complete tables from which the test creates invalid inputs.
    """
    summary, models = results
    for invalid in (summary.iloc[1:], summary.assign(p05=summary.p95 + 1), summary.assign(n=0)):
        with pytest.raises(ValueError, match="Fivemile"):
            write_report(tmp_path, invalid, models)
    with pytest.raises(ValueError, match="whole-host"):
        write_report(tmp_path, summary, models.iloc[:-1])
    assert not list(tmp_path.iterdir())
