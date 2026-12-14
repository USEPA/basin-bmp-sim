"""Map predicted tile exposure and show signed phosphorus changes on the same land."""

from matplotlib import rc_context
from matplotlib.colors import LinearSegmentedColormap, Normalize
from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from matplotlib.ticker import PercentFormatter


def draw_transport(tables, hucs, pieces, path):
    """Draw the HUC screen and the three no-till TP scenarios.

    Parameters
    ----------
    tables : dict
        Transport tables, including the geographic and effect comparisons.
    hucs, pieces : geopandas.GeoDataFrame
        Source geography with split hosts and HUC12 identifiers.
    path : pathlib.Path
        Output SVG.
    """
    ink, muted, teal, orange = "#123541", "#465f6b", "#006e69", "#b6451e"
    fig = Figure(figsize=(12.5, 7.35), facecolor="white")
    fig.text(.05, .932, "EAST FORK LITTLE MIAMI RIVER    /    AGRICULTURAL DRAINAGE",
             weight="bold", size=10, color=teal)
    fig.text(.049, .861, "How much does tile drainage change the no-till result?",
             size=22, weight="bold", color=ink)
    fields = tables["selected_fields"]
    crop = fields.candidate_ha.sum()
    tile = fields.tile_crop_ha.sum()
    fig.text(.05, .807, f"The {fields.pid.nunique()} selected parcels contain {crop:.1f} ha of mapped crops. "
             f"AgTile-US flags {tile:.1f} ha ({tile/crop:.1%}) as likely tile-drained.",
             size=12, color=muted)

    ax = fig.add_axes([.037, .264, .399, .448])
    areas = tables["huc_screen"].set_index("huc12")
    share = areas.tile_crop_ha / areas.candidate_ha
    cmap = LinearSegmentedColormap.from_list("drains", ["#edf3ee", "#86c1b9", "#00575e"])
    norm = Normalize(0, 1)
    hucs.plot(ax=ax, column=hucs.huc12.map(share), cmap=cmap, norm=norm, linewidth=.65, edgecolor="#617f83")
    hosts = pieces[pieces.pid.astype(str).isin(fields.pid)].dissolve(by="pid")
    hosts.representative_point().plot(ax=ax, color=orange, markersize=28, edgecolor="white", linewidth=1.1)
    ax.set_axis_off()
    fig.text(.05, .731, "Likely tile area by subwatershed", weight="bold", color=ink, size=13)
    fig.text(.05, .704, "Share of eligible cultivated hectares", color=muted, size=10)
    scale = fig.add_axes([.067, .234, .314, .016])
    bar = fig.colorbar(ax.collections[0], cax=scale, orientation="horizontal",
                       format=PercentFormatter(1), ticks=[0, .25, .5, .75, 1])
    bar.outline.set_visible(False)
    scale.tick_params(length=0, colors=muted, labelsize=9)
    fig.text(.067, .159, "●", size=12, color=orange)
    fig.text(.086, .16, "Selected host locations", size=10, color=muted)

    fig.text(.495, .731, "No-till benefit under three phosphorus splits", weight="bold",
             color=ink, size=13)
    fig.text(.495, .696, "Total phosphorus reduction at the field edge  (kg/yr)", color=muted, size=10)
    panel = fig.add_axes([.535, .283, .412, .31])
    df = tables["tile_comparison"]
    df = df[df.cps == 329].set_index("case").loc[["tile_low", "tile_mean", "tile_high"]]
    panel.axhline(0, color="#82949b", linewidth=1)
    handles = []
    for key, label, color, marker, offset in (
            ("mapped_kg_yr", "Only mapped tile area", teal, "o", 11),
            ("all_crop_as_tiled_kg_yr", "All cultivated area", orange, "s", -16)):
        y = df[key]
        handles.append(Line2D([], [], color=color, marker=marker, lw=2, label=label))
        panel.plot(range(3), y, color=color, marker=marker, lw=2, markersize=7)
        for i, value in enumerate(y):
            panel.annotate(f"{value:.1f}", (i, value), xytext=(0, offset),
                           textcoords="offset points", ha="center", weight="bold", size=10, color=color)
    panel.set_xticks([0, 1, 2], ["42%", "69%", "96%"])
    panel.set(xlim=(-.22, 2.22), ylim=(-17, 63), yticks=[0, 20, 40, 60])
    panel.spines[:].set_visible(False)
    panel.tick_params(length=0, labelcolor=muted, labelsize=10)
    panel.set_axisbelow(True)
    panel.yaxis.grid(color="#dce5e4", lw=.7)
    panel.set_xlabel("Assumed tile share of annual TP on drained land", labelpad=10, color=muted)
    fig.legend(handles=handles, loc="center", bbox_to_anchor=(.718, .644), frameon=False,
               labelcolor=ink, ncol=2, fontsize=10)
    fig.text(.495, .154, "Negative values mean more phosphorus leaves the field.", size=10, color=ink)
    fig.text(.05, .087, "These sensitivity cases use a 2017 drainage map and illustrative efficiencies. "
             "Actual tile locations and practice effects remain uncertain.", color=muted, size=10)
    fig.text(.05, .045, "Sources    AgTile-US v1, Valayamkunnath et al. (2020), CC BY 4.0    •    "
             "Annual NLCD 2024    •    Pease et al. (2018)    •    Statistical CPS 329 inputs", size=9, color=muted)
    with rc_context({"svg.fonttype": "none", "svg.hashsalt": "east-fork-transport"}):
        fig.savefig(path, format="svg", metadata={"Date": None, "Title": "East Fork tile drainage sensitivity"})
