"""Check the East Fork incremental-load assumption with two synthetic fields."""
import logging

import numpy as np
import pytest

from basin_bmp_sim.bmp_generation.strategy import BMPStrategy
from basin_bmp_sim.science.annual.evaluator import evaluate_annual_inventory
from basin_bmp_sim.science.annual.inputs import PreparedAnnualInputs


def test_untreated_contribution_cancels_in_paired_mass_only():
    """Separate the effects of an extra tributary and downstream attenuation."""
    inventory = BMPStrategy({
        "schema_version": 1, "base_seed": 33, "n_realizations": 1, "max_placements": 1,
        "deterministic_design": True, "practices": [{"cps": 340, "weight": 1}],
        "parcels": [
            dict(pid="A", area_ha=100., perim_m=4000., weight=1, eligible_cps=[340]),
            dict(pid="B", area_ha=200., perim_m=6000., weight=0, eligible_cps=[]),
        ],
    }).generate(1, 33)
    # A receives a cover crop. B is an independent tributary with a new load
    # draw per realization. Compare their separate gauges with the confluence.
    a = dict(ndr_f_to_s=.8, ndr_s_to_o=.5, sdr_f_to_s=.4, sdr_s_to_o=.3)
    b = dict(ndr_f_to_s=.5, ndr_s_to_o=.6, sdr_f_to_s=.2, sdr_s_to_o=.4)
    inputs = PreparedAnnualInputs(
        parcel_ids=("A", "B"), pid_to_index={"A": 0, "B": 1}, pollutants=("TN", "TP", "TSS"),
        parcel_area_ha=(100., 200.), parcel_perim_m=(4000., 6000.), parcel_up_idxs=((), ()),
        outlet_oids=("A_only", "B_only", "both", "below"),
        parcel_out_oids=(("A_only", "both", "below"), ("B_only", "both", "below")),
        outlet_target_map={}, outlet_mean_map={},
        delivery_coeffs={
            ("A", "A_only"): a, ("A", "both"): a, ("B", "B_only"): b, ("B", "both"): b,
            ("A", "below"): dict(a, ndr_s_to_o=.25, sdr_s_to_o=.15),
            ("B", "below"): dict(b, ndr_s_to_o=.3, sdr_s_to_o=.2),
        },
        load_generation_mode="statistical", bmp_cps=(340,), pathway_names=("surface",),
        pollutant_load_rate_is_aggregate=True, pollutant_load_rate_pathway_fractions={"surface": 1.},
        pollutant_load_rate_stats=(
            ({"value": 25.}, {"value": 1.3}, {"value": 250.}),
            ({"min": 5., "max": 30.}, {"min": .5, "max": 2.}, {"min": 100., "max": 500.}),
        ),
        bmp_efficiency_stats={340: tuple({"surface": {"value": e}} for e in (.35, .40, .60))},
    )
    extra = []
    for seed in (42, 1234):
        values, impacts = evaluate_annual_inventory(
            {"bmp_fail_rate": 0.}, inputs, inventory, np.random.default_rng(seed),
            logging.getLogger(__name__), attributed_impacts=True,
        )
        extra.append(values["TN_export"]["B_only"]["baseline"])
        # Multiply rates by hectares and both delivery factors to get A's
        # baseline and the bounds on B's contribution in kg/yr.
        for metric, baseline, fraction, lower, upper in (
            ("TN_export", 1000., .35, 300., 1800.),
            ("TP_export", 52., .40, 30., 120.),
            ("TSS_export", 3000., .60, 1600., 8000.),
        ):
            gauges = values[metric]
            outside = gauges["B_only"]["baseline"]
            assert lower <= outside <= upper
            assert gauges["B_only"]["scenario"] == pytest.approx(outside)
            assert gauges["A_only"]["baseline"] == pytest.approx(baseline)
            for stage in ("baseline", "scenario"):
                assert gauges["both"][stage] == pytest.approx(gauges["A_only"][stage] + outside)
                assert gauges["below"][stage] == pytest.approx(gauges["both"][stage] / 2)
            reduction = gauges["both"]["baseline"] - gauges["both"]["scenario"]
            assert reduction == pytest.approx(baseline * fraction)
            assert reduction / gauges["both"]["baseline"] < fraction
            # Additional retention on the treated route changes the benefit.
            assert gauges["below"]["baseline"] - gauges["below"]["scenario"] == pytest.approx(reduction / 2)
            assert impacts[0]["changes"][metric] == pytest.approx({
                "A_only": -reduction, "B_only": 0., "both": -reduction, "below": -reduction / 2,
            })
    assert extra[0] != extra[1]
