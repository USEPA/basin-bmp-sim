"""Map in-domain parcel coverage and the Fivemile control host footprint."""

from matplotlib import rc_context
from matplotlib.figure import Figure
from matplotlib.patches import Patch
from mpl_toolkits.axes_grid1.anchored_artists import AnchoredSizeBar
from shapely import get_parts
from shapely.ops import polylabel


FIVEMILE = "050902021102"
INK = "#193945"
MUTED = "#466270"
ACCENT = "#c1561d"


def write_map(hucs, pieces, outlets, path, crop_mask):
    """Write an SVG showing control coverage, with distances in UTM zone 17N.

    Parameters
    ----------
    hucs : geopandas.GeoDataFrame
        In-domain polygons with HUC12 codes and source coverage percentages.
    pieces : geopandas.GeoDataFrame
        Source parcels split by HUC12 with control eligibility and crop_ha.
    outlets : geopandas.GeoDataFrame
        Stored reporting locations including outlet 1.
    path : pathlib.Path
        Destination for the SVG with an embedded crop layer.
    crop_mask : geopandas.GeoDataFrame
        Annual NLCD class 82 clipped to eligible hosts in Fivemile Creek.
    """
    layers = (hucs, pieces, outlets, crop_mask)
    if any(layer.crs is None or layer.crs.to_epsg() != 32617 for layer in layers):
        raise ValueError("The East Fork map requires EPSG:32617 for its scale bars")
    focus = hucs[hucs["huc12"] == FIVEMILE]
    fields = pieces[pieces["huc12"] == FIVEMILE]
    outlet = outlets.loc[outlets["oid"].astype(str) == "1", "geometry"].item()
    coverage = (hucs.area * hucs["source_coverage_pct"]).sum() / hucs.area.sum()
    eligible = fields[fields["control_eligible"]]
    eligible_ha = eligible.area.sum() / 10000
    crop_ha = eligible["crop_ha"].sum()

    fig = Figure(figsize=(13, 8.8), facecolor="white")
    left = fig.add_axes((.03, .19, .45, .59))
    right = fig.add_axes((.52, .19, .45, .59))
    fig.text(.04, .95, "EAST FORK LITTLE MIAMI RIVER   /   OHIO", size=10, color=MUTED, weight="bold")
    fig.text(.04, .89, "Land represented by the modeled parcels", size=22, color=INK, weight="bold")
    fig.text(.04, .82, "A    Source coverage by HUC12", size=14, color=INK, weight="bold")
    fig.text(.53, .82, f"B    Fivemile Creek   ·   {FIVEMILE}", size=14, color=INK, weight="bold")
    fig.text(.04, .785, f"Source parcels cover {coverage:.2f}% of the modeled domain.", size=10, color=MUTED)
    fig.text(.53, .785, f"{focus['source_coverage_pct'].item():.2f}% covered   ·   "
             f"{crop_ha:,.0f} of {eligible_ha:,.0f} eligible host ha in class 82", size=10, color=MUTED)

    colors = ["#e6efef", "#bededb", "#80bfbc", "#337777", "#0a454c"]
    levels = (10, 25, 40, 55)
    bins = [sum(p >= edge for edge in levels) for p in hucs["source_coverage_pct"]]
    hucs.plot(ax=left, color=[colors[i] for i in bins], edgecolor="#728f98", linewidth=.5)
    focus.boundary.plot(ax=left, color=ACCENT, linewidth=2)
    for code, geom, index in zip(hucs["huc12"], hucs.geometry, bins):
        # Keep each label inside the widest part of its main polygon.
        center = polylabel(max(get_parts(geom), key=lambda part: part.area), tolerance=30)
        left.text(center.x, center.y, code[-4:], ha="center", va="center", weight="bold",
                  size=8, color="white" if index >= 3 else INK)
    left.scatter(outlet.x, outlet.y, marker="o", s=55, color=INK, edgecolor="white", zorder=4)
    left.annotate("Outlet 1\nStored point, unverified", (outlet.x, outlet.y),
                  xytext=(.04, .69), textcoords="axes fraction", size=9, color=INK,
                  arrowprops={"arrowstyle": "-", "relpos": (.10, 0), "color": INK, "lw": .8})
    labels = ["<10%", "10–<25%", "25–<40%", "40–<55%", "≥55%"]
    crop, host, excluded, gap = "#08685f", "#80c4bf", "#d97837", "#e5e6e0"
    focus.plot(ax=right, color=gap)
    fields.plot(ax=right, color=[host if ok else excluded for ok in fields["control_eligible"]])
    # Rasterize only the dense pixel boundaries for display. Areas use the original intersections.
    if not crop_mask.empty:
        crop_mask.plot(ax=right, color=crop, edgecolor="none", rasterized=True)
    fields.boundary.plot(ax=right, color="white", linewidth=.2)
    focus.boundary.plot(ax=right, color=INK, linewidth=.9)
    legend = dict(frameon=False, loc="upper center", handlelength=1.2,
                  handletextpad=.4, columnspacing=1, fontsize=9)
    fig.legend(handles=[Patch(color=c, label=s) for c, s in zip(colors, labels)],
               ncol=5, bbox_to_anchor=(.255, .16), **legend)
    fig.legend(handles=[Patch(color=crop, label="Class 82 in eligible hosts"),
                        Patch(color=host, label="Remaining eligible host area"),
                        Patch(color=excluded, label="Excluded hosts"),
                        Patch(color=gap, label="Outside source parcels")],
               ncol=2, bbox_to_anchor=(.745, .175), **legend)

    for ax, km in ((left, 10), (right, 2)):
        ax.set_axis_off()
        ax.set_aspect("equal")
        ax.text(.05, .96, "N\n▲", transform=ax.transAxes, ha="center", va="top", color=INK, size=10)
        ax.add_artist(AnchoredSizeBar(ax.transData, km * 1000, f"{km} km", loc="lower right",
                                     color=INK, size_vertical=km * 35, frameon=False, sep=4))
    fig.text(.04, .094, "Labels show the last four digits of each HUC12. The orange outline marks Fivemile Creek.",
             size=10, color=MUTED)
    fig.text(.04, .058, "USGS Annual NLCD 2024 class 82 maps cultivated crops at 30 m. It cannot identify prior BMP adoption or establish suitability.",
             size=10, color=MUTED)
    fig.text(.04, .022, "Grid north   ·   WGS 84 / UTM zone 17N   ·   Coverage measures land area only.",
             size=9, color=MUTED)
    with rc_context({"svg.fonttype": "none", "svg.hashsalt": "east-fork-landscape", "svg.image_inline": True}):
        fig.savefig(path, format="svg", dpi=200, metadata={"Date": None, "Title": "East Fork parcel coverage"})
