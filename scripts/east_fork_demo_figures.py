"""Render the review plates from the same machine-readable tables as the report."""

from matplotlib import rc_context
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
from matplotlib.ticker import StrMethodFormatter

from scripts.east_fork_pilot_summary import SHARES


INK, TEAL, BLUE, RUST = "#153745", "#00756b", "#3567a1", "#aa4c25"
COLORS = [BLUE, TEAL, RUST]
NAMES = ["No-till", "Cover crops", "Nutrient management"]
POLLUTANTS = {"TN": "Total nitrogen", "TP": "Total phosphorus", "TSS": "Suspended solids"}
STEPS = ["statistical", "statistical_surface", "plet_surface", "plet_rusle"]
LABELS = ["Statistical", "Surface only", "PLET coefficients", "PLET/RUSLE"]


def _plate(number, title, subtitle, note):
    """Create a common canvas for a report or a standalone graphic.

    Parameters
    ----------
    number : int
        Figure number.
    title, subtitle, note : str
        Main takeaway, experimental scope and interpretation.

    Returns
    -------
    matplotlib.figure.Figure
        Unpopulated plate with a common header and footer.
    """
    fig = Figure(figsize=(11, 6.6), facecolor="white")
    fig.text(.045, .933, f"EAST FORK     /     {number:02d}", color=TEAL, weight="bold", size=11)
    fig.text(.045, .855, title, size=21, weight="bold")
    fig.text(.045, .801, subtitle, size=11)
    fig.text(.045, .045, note, size=10, linespacing=1.45)
    return fig


def _benefits(summary):
    """Compare analytical program means with the simulated outcome spread.

    Parameters
    ----------
    summary : pandas.DataFrame
        Full pilot results.

    Returns
    -------
    matplotlib.figure.Figure
        Six panels with common scales across the two constraints for each pollutant.
    """
    fig = _plate(1, "How much can each practice reduce?",
                 "Fivemile crop units   /   Uniform order of offers   /   Reference response   /   Annual kg avoided",
                 "Dots show expected reductions for the sampled plans. Lines span the simulated 5th to 95th percentiles.\n"
                 "Each column uses its own scale. These are crop-source changes under assumed starting loads and treatment effects.")
    axes = fig.subplots(2, 3, sharex="col")
    fig.subplots_adjust(left=.215, right=.968, top=.653, bottom=.215, hspace=.55, wspace=.20)
    rows = summary.query("case == 'statistical' and rule == 'uniform'")
    for i, limit in enumerate(("matched", "budget")):
        label = "Same enrolled units" if i == 0 else "Same public cap"
        fig.text(.045, (.687, .423)[i], label, size=11, weight="bold", color=TEAL)
        for j, (pol, name) in enumerate(POLLUTANTS.items()):
            ax = axes[i, j]
            if i == 0:
                ax.set_title(name, size=12, weight="bold", pad=18)
            group = rows[(rows["limit"] == limit) & (rows.pollutant == pol)].sort_values("cps")
            for k, row in enumerate(group.itertuples()):
                ax.hlines(2 - k, row.p05, row.p95, color=COLORS[k], lw=2.1)
                ax.scatter(row.integrated, 2 - k, color=COLORS[k], s=63, edgecolor="white", zorder=3)
            ax.set(ylim=(-.45, 2.45), yticks=[2, 1, 0], yticklabels=NAMES if j == 0 else [""] * 3)
            ax.set_xlim(0, 1.06 * rows[(rows.pollutant == pol) & (rows.limit != "prior")].p95.max())
            ax.xaxis.set_major_formatter(StrMethodFormatter("{x:,.0f}"))
            ax.locator_params(axis="x", nbins=4)
            ax.tick_params(axis="x", labelsize=9)
            ax.grid(axis="x", color="#dbe3e5")
    return fig


def _uncertainty(table):
    """Compare the spread in one practice and in a matched practice difference.

    Parameters
    ----------
    table : pandas.DataFrame
        Integrated variance shares with observed finite-grid shares.

    Returns
    -------
    matplotlib.figure.Figure
        Variance shares with absolute standard deviations.
    """
    fig = _plate(2, "What drives uncertainty in nitrogen reductions?",
                 "Fivemile   /   Same enrolled units   /   Uniform offers   /   Analytical shares for the sampled plans",
                 "SD is the standard deviation of annual benefits or paired differences, in kg/yr. Shares are conditional on the model.\n"
                 "340 − 590 means cover crops minus nutrient management. Small components may be invisible at this scale.")
    ax = fig.add_axes([.29, .235, .54, .455])
    focus = table.query("pollutant == 'TN' and limit == 'matched' and left_cps == 340")
    palette = [BLUE, TEAL, RUST, "#b2c7e2"]
    names = ["Implementation", "Shared inputs", "Interaction", "Field differences"]
    specs = [(None, "statistical", "Cover crops alone"), (None, "shared_load", "Cover crops, shared load"),
             (590, "statistical", "340 − 590, reference"),
             (590, "linked_response", "340 − 590, linked ranks"), (590, "mapped", "340 − 590, mapped credit"),
             (590, "plet_surface", "340 − 590, PLET surface")]
    ys = [5.5, 4.5, 3, 2, 1, 0]
    for y, (right, case, _) in zip(ys, specs):
        row, = focus[(focus.case == case) & (focus.right_cps.fillna(0) == (right or 0))].itertuples()
        start = 0.
        for key, color in zip(SHARES, palette):
            value = getattr(row, key) * 100
            ax.barh(y, value, left=start, height=.61, color=color)
            if value >= 12:
                ax.text(start + value / 2, y, f"{value:.1f}%", ha="center", va="center",
                        color=INK if color == palette[-1] else "white", size=10, weight="bold")
            start += value
        ax.text(117, y, f"{row.variance**.5:,.1f}", ha="right", va="center", size=11)
    ax.text(117, 6.25, "SD", ha="right", weight="bold")
    ax.set(yticks=ys, yticklabels=[s[2] for s in specs], xlim=(0, 100), xticks=[], ylim=(-.45, 6))
    ax.axhline(3.75, lw=.9, color="#d6e2e4")
    fig.legend([Patch(color=c) for c in palette], names, ncol=4, loc="lower left", bbox_to_anchor=(.037, .695))
    return fig


def _precision(table):
    """Display the matched TN rank estimate, analytical value and sampling error.

    Parameters
    ----------
    table : pandas.DataFrame
        Block-based precision by number of shared draws.

    Returns
    -------
    matplotlib.figure.Figure
        Simulation against the analytical ranking for two dependence structures.
    """
    fig = _plate(3, "How stable is the practice ranking?",
                 "Larger nitrogen reduction from cover crops than nutrient management   /   Matched Fivemile land",
                 "Dots show the fraction of simulated wins. Bars extend one Monte Carlo standard error in either direction.\n"
                 "Each step keeps the preceding draws. Reusing a shared draw on more matched units does not change its ranking.")
    axes = fig.subplots(1, 2, sharey=True)
    fig.subplots_adjust(left=.10, right=.94, bottom=.245, top=.655, wspace=.17)
    for ax, case, name in zip(axes, ("statistical", "linked_response"), ("Independent coefficients", "Linked ranks")):
        rows = table.query("case == @case and pollutant == 'TN' and left_cps == 340 and right_cps == 590")
        exact = rows.exact_win.iloc[0] * 100
        ax.set_title(f"{name}   /   Exact {exact:.2f}%", weight="bold", size=12, pad=12)
        ax.grid(axis="y", color="#dbe3e5")
        ax.axhline(exact, color=RUST, ls="--", lw=1.8)
        ax.errorbar(range(len(rows)), 100 * rows.simulated_win, yerr=100 * rows.mcse, color=TEAL,
                    marker="o", lw=1.6, capsize=4, ms=6)
        ax.set(xticks=range(len(rows)), xticklabels=[f"{x:,}" for x in rows.draws],
               ylim=(34, 80), xlim=(-.35, len(rows) - .65))
        ax.set_xlabel("Distinct shared parameter sets", labelpad=9)
        ax.yaxis.set_major_formatter(StrMethodFormatter("{x:.0f}%"))
    fig.legend([Line2D([], [], color=TEAL, marker="o"), Line2D([], [], color=RUST, ls="--")],
               ["Simulation", "Analytical probability"], ncol=2, loc="lower left", bbox_to_anchor=(.034, .705))
    return fig


def _models(models):
    """Display position within a fixed-host comparison while changing one assumption at a time.

    Parameters
    ----------
    models : pandas.DataFrame
        Whole-host annual evaluator results and intermediate controls.

    Returns
    -------
    matplotlib.figure.Figure
        Three panels in the same prescribed sequence of model changes.
    """
    fig = _plate(4, "Which model change shifts the leading practice?",
                 "Separate deterministic comparison   /   Ten whole East Fork hosts   /   Each row scales to its largest reduction",
                 "Read down each column. First remove subsurface credit, then substitute the surface coefficients, then change sources.\n"
                 "Values are relative within each row. Absolute loads can differ greatly. The last row uses unit erosion delivery.")
    axes = fig.subplots(1, 3)
    fig.subplots_adjust(left=.205, right=.96, top=.64, bottom=.25, wspace=.22)
    for j, (ax, (pol, name)) in enumerate(zip(axes, POLLUTANTS.items())):
        for i, case in enumerate(STEPS):
            values = models.query("case == @case and pollutant == @pol").sort_values("cps").reduction_kg_yr.to_numpy()
            for k, value in enumerate(values):
                ax.barh(3 - i + .21 * (1 - k), 100 * value / values.max(), height=.18, color=COLORS[k])
        ax.set(yticks=[3, 2, 1, 0], yticklabels=LABELS if j == 0 else [""] * 4,
               xlim=(0, 103), xticks=[0, 50, 100], ylim=(-.55, 3.55))
        ax.xaxis.set_major_formatter(StrMethodFormatter("{x:.0f}%"))
        ax.set_title(name, weight="bold", size=12, pad=12)
        ax.grid(axis="x", color="#dbe3e5")
    fig.legend([Patch(color=c) for c in COLORS], NAMES, ncol=3, loc="lower left", bbox_to_anchor=(.035, .7))
    return fig


def figures(folder, tables):
    """Write four editable SVG files and a multipage vector PDF.

    Parameters
    ----------
    folder : pathlib.Path
        New figure directory.
    tables : dict
        Analysis tables with the matched model comparison.
    """
    folder.mkdir()
    style = {"svg.fonttype": "none", "svg.hashsalt": "east-fork", "pdf.fonttype": 42,
             "font.family": "DejaVu Sans", "font.size": 10, "text.color": INK, "axes.labelcolor": INK,
             "axes.titlecolor": INK, "xtick.color": INK, "ytick.color": INK, "axes.axisbelow": True,
             "xtick.major.size": 0, "ytick.major.size": 0, "legend.frameon": False,
             **{f"axes.spines.{edge}": False for edge in ("left", "right", "top", "bottom")}}
    with rc_context(style), PdfPages(folder / "east_fork.pdf", metadata={"CreationDate": None}) as pdf:
        for name, draw in (("summary", _benefits), ("variance", _uncertainty),
                           ("convergence", _precision), ("models", _models)):
            fig = draw(tables[name])
            fig.savefig(folder / f"{name}.svg", metadata={"Date": None})
            pdf.savefig(fig)
            fig.clear()
