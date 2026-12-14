"""Check the paired rainfall grid against the East Fork workbook."""

import pytest

from scripts.east_fork_source_climate import ROOT, rain_pairs
from utils.download_wbd_huc12 import read_initial_plet_export


def test_east_fork_pairs_keep_both_workbook_constraints():
    """Preserve annual precipitation and event depth for every candidate."""
    book = read_initial_plet_export(ROOT / "reference/EastFork_plet_inputs.xlsx")
    ambiguous = {"050902021005", "050902021101"}
    assert len(book) == 18 and ambiguous <= set(book.huc_id)
    for row in book.itertuples(index=False):
        annual = 25.4 * row.annual_precip_in
        event = 25.4 * row.avg_rain_in
        pairs = rain_pairs(annual, row.rain_days, event)
        if row.huc_id in ambiguous:
            assert pairs == [(2 * day / 1000, day / 1000) for day in range(420, 451)]
        else:
            assert len(pairs) == 1
        for correction, fraction in pairs:
            effective_days = row.rain_days * fraction
            assert annual * correction == pytest.approx(effective_days * event, abs=1e-8)


def test_rain_pair_search_rejects_invalid_or_incompatible_inputs():
    """Never silently fall back to an arbitrary correction pair."""
    with pytest.raises(ValueError, match="positive finite"):
        rain_pairs(1100., 0., 15.)
    with pytest.raises(ValueError, match="No compatible"):
        rain_pairs(1100., 150., 100.)
