"""Summarize source composition and the regional transfer without implying delivery."""

from matplotlib import rc_context
from matplotlib.figure import Figure
from matplotlib.patches import Patch


def draw_sources(tables, path):
    """Render annual mass composition and the managed surface sensitivity.

    Parameters
    ----------
    tables : dict
        Verified source report frames.
    path : pathlib.Path
        Standalone SVG destination.
    """
    ink, muted = "#173a45", "#475f69"
    colors = ["#25857a", "#c36b2d", "#426591"]
    classes = tables["land_classes"]
    totals = classes.groupby("pollutant")[["plet_runoff_kg_yr", "plet_sediment_kg_yr",
                                            "plet_groundwater_kg_yr"]].sum()
    shares = totals.div(totals.sum(axis=1), axis=0) * 100
    fig = Figure(figsize=(11, 7.1), facecolor="white")
    fig.text(.057, .941, "EAST FORK LITTLE MIAMI RIVER   /   ANNUAL SOURCES", color=muted, weight="bold")
    fig.text(.055, .875, "Where do the modeled nutrients come from?", size=21, color=ink, weight="bold")
    fig.text(.057, .819, "PLET/RUSLE   •   2,563 modeled parcels   •   Unit delivery   •   Illustrative livestock excluded",
             color=muted, size=11)
    ax = fig.add_axes([.06, .565, .9, .212])
    ax.set(xlim=(-19, 118), ylim=(-.5, 1.5))
    ax.axis("off")
    for pol, y, name in (("TN", 1, "Nitrogen"), ("TP", 0, "Phosphorus")):
        ax.text(-19, y, name, va="center", fontsize=11, color=ink, weight="bold")
        left = 0
        for shade, value in zip(colors, shares.loc[pol]):
            ax.barh(y, value, left=left, height=.57, color=shade)
            if value > 8:
                ax.text(left + value / 2, y, f"{value:.1f}%", color="white", ha="center", va="center",
                        size=10, weight="bold")
            else:
                ax.text(left + value / 2, y + .33, f"{value:.1f}%", ha="center", va="bottom", size=9, color=ink)
            left += value
        ax.text(118, y, f"{totals.loc[pol].sum()/1000:,.1f} t/yr", ha="right", va="center", color=ink, size=10)
    labels = ("Runoff chemistry", "Sediment-associated", "Groundwater proxy")
    fig.legend(handles=[Patch(color=c, label=s) for c, s in zip(colors, labels)], loc="center",
               bbox_to_anchor=(.5, .531), frameon=False, ncol=3, labelcolor=ink)
    fig.text(.057, .455, "Fivemile Creek   /   How much does the comparison site matter?",
             color=ink, size=14, weight="bold")
    cases = tables["managed_comparison"]
    hectares = cases.transfer_ha.iloc[0]
    fig.text(.057, .408, f"Change in statistical surface load over {hectares:,.0f} ha when using Ohio managed-field rates.",
             color=muted, size=10.5)
    for x, pol, name in ((.06, "TN", "Nitrogen"), (.545, "TP", "Phosphorus")):
        delta = cases[cases.pollutant == pol].set_index("watershed").change_kg_yr / 1000
        panel = fig.add_axes([x, .215, .395, .131])
        panel.set_title(f"{name}  (metric tons/year)", loc="left", color=ink, size=10, pad=6)
        panel.axvline(0, color="#98a7ab", linestyle="--", lw=1)
        sites = delta.drop("pooled")
        panel.scatter(sites, [1] * len(sites), color=colors[0], s=66)
        panel.scatter(delta["pooled"], 0, marker="D", color=ink, s=54)
        panel.annotate(f'{delta["pooled"]:+.2f}', (delta["pooled"], 0), xytext=(10, -3),
                       textcoords="offset points", size=10, color=ink, weight="bold")
        panel.set_ylim(-.55, 1.5)
        panel.set_xlim(min(0, sites.min()) - .09 * sites.max(), 1.14 * sites.max())
        panel.set_yticks([])
        panel.spines[["top", "left", "right"]].set_visible(False)
        panel.spines["bottom"].set_color("#98a7ab")
        panel.tick_params(axis="x", colors=muted, labelsize=9)
    fig.text(.057, .126, "Circles show four Coshocton watersheds. Two phosphorus values coincide. Diamonds show the equal-weight mean.",
             size=9.5, color=muted)
    fig.text(.057, .082, "Zero is the uniform statistical background. Differences describe transferred source rates, before any new treatment.",
             size=9.5, color=muted)
    fig.text(.057, .038, "Sources   •   East Fork deterministic controls and crop masks   •   USDA MANAGE v6, records 391–398",
             size=9, color=muted)
    with rc_context({"svg.fonttype": "none", "svg.hashsalt": "east-fork-sources"}):
        fig.savefig(path, format="svg", metadata={"Date": None, "Title": "East Fork annual source comparison"})
