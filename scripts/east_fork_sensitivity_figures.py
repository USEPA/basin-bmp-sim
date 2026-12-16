"""Show paired Fivemile decisions and hydraulic contact from retained results."""

from itertools import product

from matplotlib.ticker import MaxNLocator, PercentFormatter, StrMethodFormatter
import numpy as np
import pandas as pd


INK, TEAL, RUST = "#163747", "#007569", "#ad4e24"
PATHS = {
    "loads": ("Fixed split", "Variable rates", INK, "s"),
    "paths_narrow": ("Narrow split", "Variable rates", "#376aa1", "^"),
    "paths_wide": ("Wide split", "Variable rates", TEAL, "o"),
    "paths_uniform": ("Wide split", "Uniform rates", RUST, "D"),
}
SHARING = {"loads": "Independent\nfields", "neighborhood": "1 km cells", "regional": "One regional\ndraw"}
CONTACT = {"high_bypass": "Least contact\non high loads", "independent": "Independent\nassignment",
           "low_bypass": "Most contact\non high loads"}


def _pathways(data, plate):
    """Compare the two practices on the same land under each offer rule.

    Parameters
    ----------
    data : pandas.DataFrame
        Annual model differences and simulated deep shares of enrolled TN.
    plate : callable
        Shared figure constructor.

    Returns
    -------
    matplotlib.figure.Figure
        Annual differences and counts of nutrient management wins by case.
    """
    rows = data[data.case.isin(PATHS)]
    keys = ["case", "rule", "inventory", "landscape_seed"]
    grid = set(product(PATHS, ("uniform", "area", "drainage"), rows.inventory.unique(),
                       rows.landscape_seed.unique()))
    missing = rows.deep_fraction.isna()
    if (not grid or len(rows) != len(grid) or set(rows[keys].itertuples(index=False, name=None)) != grid
            or not np.isfinite(rows.difference_kg_yr).all() or not rows.deep_fraction.dropna().between(0, 1).all()
            or rows.loc[missing, "difference_kg_yr"].abs().gt(1e-9).any()):
        raise ValueError("Incomplete or invalid Fivemile nitrogen threshold comparison")
    fig = plate(8, "When does nutrient management overtake cover crops?",
                "All three offer rules   /   Identical land within each pair   /   Nominal nitrogen effects",
                "Above zero, cover crops avoid more nitrogen. Counts include each offer rule, plan and map with positive enrolled mass.\n"
                "Under the nominal effects, the practices tie when one third of enrolled nitrogen follows the deep pathway.")
    ax = fig.add_axes([.135, .246, .53, .43])
    ax.grid(color="#e1eaeb")
    ax.axhline(0, lw=1.15, color="#93aab0")
    ax.axvline(1 / 3, lw=1.3, ls="--", color=INK)
    ax.text(1 / 3, 1.035, "33⅓%  ·  Tie", transform=ax.get_xaxis_transform(), ha="center",
            color=INK, size=10, weight="bold")
    ax.xaxis.set_major_locator(MaxNLocator(nbins=7, steps=[1, 2, 5, 10]))
    ax.xaxis.set_major_formatter(PercentFormatter(1, decimals=1))
    if rows.difference_kg_yr.abs().max() >= 10:
        ax.yaxis.set_major_formatter(StrMethodFormatter("{x:,.0f}"))
    ax.set_xlabel("Share of enrolled nitrogen in deep flow", labelpad=8, color=INK)
    ax.set_ylabel("Cover crops minus nutrient management\nNitrogen avoided (kg/yr)", labelpad=10, color=INK)
    fig.text(.715, .7, "Nutrient management wins", weight="bold", color=INK, size=11)
    for i, (case, (split, rates, color, marker)) in enumerate(PATHS.items()):
        selected = rows[(rows.case == case) & ~missing]
        ax.scatter(selected.deep_fraction, selected.difference_kg_yr, color=color, marker=marker,
                   alpha=.74, s=36, edgecolors="white", linewidth=.5, zorder=4)
        y = .614 - i * .112
        ax.scatter(.725, y, transform=fig.transFigure, clip_on=False, color=color, s=50, marker=marker)
        fig.text(.747, y, split, va="center", weight="bold", color=color, size=10.5)
        fig.text(.747, y - .037, rates, va="center", size=10)
        wins = selected.difference_kg_yr.lt(-1e-9).sum()
        count = f"{wins:,} / {len(selected):,}" if len(selected) else "—"
        fig.text(.965, y, count, va="center", ha="right", size=10.5)
    if missing.all():
        ax.text(.5, .75, "No enrolled nitrogen", ha="center", transform=ax.transAxes)
    ax.margins(x=.09, y=.1)
    return fig


def _dependence(paired, contact, plate):
    """Keep the enrollment comparison and separate waterway experiment distinct.

    Parameters
    ----------
    paired, contact : pandas.DataFrame
        Paired program differences and waterway removals per landscape.
    plate : callable
        Shared figure constructor.

    Returns
    -------
    matplotlib.figure.Figure
        Mean and empirical percentile intervals on separate pollutant scales.
    """
    selected = paired[(paired.pollutant == "TN") & (paired.left == "drainage/budget/340")
                      & (paired.right == "area/budget/340") & paired.case.isin(SHARING)]
    grid = set(product(CONTACT, contact.landscape_seed.unique()))
    if (not grid or len(contact) != len(grid) or set(zip(contact.case, contact.landscape_seed)) != grid
            or not np.isfinite(contact.removed_kg_yr).all() or len(selected) != len(SHARING)
            or set(selected.case) != set(SHARING) or not np.isfinite(selected[["p05", "mean", "p95"]]).all().all()
            or (selected.p05 > selected.p95).any()):
        raise ValueError("Incomplete or invalid Fivemile dependence comparison")
    offers = selected.set_index("case").loc[list(SHARING), ["p05", "mean", "p95"]].to_numpy()
    by_case = contact.pivot(index="landscape_seed", columns="case", values="removed_kg_yr")[list(CONTACT)]
    removal = np.stack([by_case.quantile(.05), by_case.mean(), by_case.quantile(.95)], axis=1)
    fig = plate(9, "Where are the high loads and do they reach treatment?",
                "Two separate experiments   /   Dots show means   /   Lines span the 5th to 95th percentiles",
                "On the left, positive values favor adding drainage to area weighting when offering cover crops.\n"
                "On the right, each map keeps the same waterway designs and reassigns the same contact fractions among sites.")
    panels = [
        ("Cover crops under a common cap", "Area and drainage minus area alone", SHARING, offers, "TN avoided (kg/yr)"),
        ("Waterways on fixed sites", "Contact by sediment load", CONTACT, removal, "TSS removed (kg/yr)"),
    ]
    for i, (title, subtitle, labels, values, unit) in enumerate(panels):
        left = .045 + .47 * i
        fig.text(left, .679, title, weight="bold", color=TEAL, size=12)
        fig.text(left, .632, subtitle, size=10.5)
        ax = fig.add_axes([left + .13, .255, .295, .33])
        ax.set(yticks=range(3), yticklabels=list(labels.values()), ylim=(2.5, -.5))
        ax.set_xlabel(unit, color=INK, labelpad=8)
        ax.grid(axis="x", color="#dae5e6")
        ax.axvline(0., lw=1, color="#9eb5bb")
        ax.locator_params(axis="x", nbins=4)
        if np.abs(values).max() >= 10:
            ax.xaxis.set_major_formatter(StrMethodFormatter("{x:,.0f}"))
        ax.tick_params(axis="x", labelsize=9)
        ax.hlines(range(3), values[:, 0], values[:, 2], color=TEAL, linewidth=2.6)
        ax.scatter(values[:, 1], range(3), color=RUST, s=70, edgecolors="white", zorder=3)
    return fig


def sensitivity_plates(pilot, plate):
    """Read the pilot's paired results and render two sensitivity figures.

    Parameters
    ----------
    pilot : pathlib.Path
        Finished pilot directory.
    plate : callable
        Shared figure constructor for the offline report.

    Returns
    -------
    list of tuple
        SVG filename stems and figures in PDF order.
    """
    dtype = {"landscape_seed": str}
    threshold = pd.read_csv(pilot / "tn_threshold.csv", dtype=dtype)
    paired = pd.read_csv(pilot / "paired.csv")
    contact = pd.read_csv(pilot / "load_contact/load_contact.csv", dtype=dtype)
    return [("pathways", _pathways(threshold, plate)), ("dependence", _dependence(paired, contact, plate))]
