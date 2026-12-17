"""Render the Fivemile wetland experiment from its saved annual mass ledgers."""

from io import StringIO
from itertools import product
from pathlib import Path

from matplotlib import rc_context
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.figure import Figure
import numpy as np
import pandas as pd


INK, TEAL, RUST, MUTED = "#163747", "#007569", "#ad4e24", "#47616d"
PALE = "#e6efee"
POINTS = {"upper": 1341, "host": 1365, "lower": 1374}
POLLUTANTS = ("TN", "TP", "TSS")
CASES = {"none": "No contact", "half": "Fixed half", "beta": "Positive beta",
         "variable": "Zero or partial", "disconnected": "1322 bypasses", "full": "Full contact"}
POSITIONS = {1322: (65, 172), 1341: (160, 172), 1348: (160, 299),
             1365: (245, 240), 1358: (314, 150), 1367: (275, 330), 1374: (345, 240)}


def _page(number, heading, subheading):
    """Prepare a diagram in typographic points, measured from the upper left.

    Parameters
    ----------
    number : int
        Sheet number.
    heading, subheading : str
        Experiment question and scope.

    Returns
    -------
    matplotlib.axes.Axes
        Canvas for the page body.
    """
    fig = Figure(figsize=(800 / 72, 480 / 72), facecolor="white")
    ax = fig.add_axes([0, 0, 1, 1], xlim=(0, 800), ylim=(480, 0))
    ax.set_axis_off()
    ax.text(36, 32, "EAST FORK    /    FIVEMILE    /    WETLAND EXPERIMENT", color=TEAL, weight="bold")
    ax.text(764, 32, f"0{number}    /    02", color=TEAL, weight="bold", ha="right")
    ax.text(35, 65, heading, size=21, weight="bold", color=INK)
    ax.text(36, 89, subheading, size=11, color=MUTED)
    ax.hlines([106, 393], 36, 764, color=PALE)
    return ax


def _kg(value):
    """Format mean annual mass without a minus sign on rounded zeros.

    Parameters
    ----------
    value : float
        Annual mass in kilograms.

    Returns
    -------
    str
        Display value rounded to hundredths.
    """
    label = f"{value:,.2f}"
    return "0.00" if label == "-0.00" else label


def _routing(sites, outcomes, contact):
    """Show the parcel graph and changes at three nested reporting points.

    Parameters
    ----------
    sites, outcomes, contact : pandas.DataFrame
        Parcel routing, paired annual loads and contact ledgers.

    Returns
    -------
    matplotlib.figure.Figure
        Network and full-contact comparison.
    """
    example = contact.iloc[0]
    ax = _page(1, "Where does the wetland change the load?",
               f"A hypothetical {example.wetland_ha:,.2f} ha wetland (CPS 656) sits at parcel 1365 "
               f"within a {example.contributing_ha:,.2f} ha drainage area.")
    ax.text(36, 128, "Flow between parcels", size=12, weight="bold", color=INK)
    for row in sites.itertuples():
        if row.pid != POINTS["lower"]:
            ax.annotate("", POSITIONS[row.pid_down], POSITIONS[row.pid],
                        arrowprops=dict(arrowstyle="-|>", color=MUTED, lw=1.4,
                                        shrinkA=24, shrinkB=24, mutation_scale=12))
    for pid, (x, y) in POSITIONS.items():
        color = RUST if pid == 1365 else TEAL if pid in POINTS.values() else PALE
        ax.text(x, y, str(pid), ha="center", va="center", weight="bold",
                color=INK if color == PALE else "white",
                bbox=dict(boxstyle="round,pad=.55", fc=color, ec="none"))
    for label, pid in POINTS.items():
        x, y = POSITIONS[pid]
        ax.text(x + (10 if label != "upper" else 0), y + 28, "Wetland" if label == "host" else label.title(), ha="center",
                color=RUST if label == "host" else TEAL, weight="bold")
    ax.text(36, 373, "Colored parcels mark reporting points. Arrows show flow.",
            size=9, color=MUTED)
    ax.vlines(394, 124, 375, color=PALE)
    ax.text(418, 128, "Full contact   /   mean annual load (kg/yr)", size=12, weight="bold", color=INK)
    frame = outcomes[outcomes.case == "full"].groupby(["location", "pollutant"]).mean(numeric_only=True)
    for x, label in zip((418, 490, 585, 680, 764), ("Point", "Load", "Baseline", "Wetland", "Avoided")):
        ax.text(x, 151, label, color=MUTED, ha="right" if x > 490 else "left", size=9)
    for i, (point, pid) in enumerate(POINTS.items()):
        y = 173 + 74 * i
        ax.hlines(y - 15, 418, 764, color=PALE)
        ax.text(418, y, str(pid), color=RUST if point == "host" else TEAL, weight="bold")
        for j, pol in enumerate(POLLUTANTS):
            row = frame.loc[point, pol]
            ax.text(490, y + 20 * j, pol, color=INK, size=9.5)
            for x, value in zip((585, 680, 764), (row.baseline_kg_yr, row.scenario_kg_yr, row.avoided_kg_yr)):
                ax.text(x, y + 20 * j, _kg(value), ha="right", size=9.5,
                        color=TEAL if x == 764 else INK, weight="bold" if x == 764 else "normal")
    ax.text(36, 418, "The upper point is unchanged. Removal at 1365 reduces the load that reaches 1374.",
            color=INK, weight="bold", size=11)
    ax.text(36, 431, "The model passes 80% of total nitrogen (TN) and total phosphorus (TP) and 60% of suspended solids (TSS).\n"
            "Untreated loads from 1358, 1367 and 1374 also enter the lower total. The reporting points overlap, so do not sum them.",
            color=MUTED, linespacing=1.55, va="top")
    return ax.figure


def _comparison(outcomes, contact):
    """Compare mean avoided mass with contact across matched landscapes.

    Parameters
    ----------
    outcomes, contact : pandas.DataFrame
        Annual loads and corresponding wetland mass ledgers.

    Returns
    -------
    matplotlib.figure.Figure
        Six-case paired comparison.
    """
    lower = outcomes[outcomes.location == "lower"]
    avoided = lower.groupby(["case", "pollutant"]).avoided_kg_yr.mean().unstack()
    nitrogen = contact[contact.pollutant == "TN"].groupby("case").sum(numeric_only=True)
    count = lower.landscape_id.nunique()
    scope = "Results for 1 matched landscape" if count == 1 else f"Means for {count:,} matched landscapes"
    ax = _page(2, "How much of the load reaches the wetland?",
               f"{scope}. All six cases use the same wetland inventory. Gross pool cost is ${lower.cost_usd.iloc[0]:,.2f}.")
    ax.text(36, 132, "Contact assumption", size=12, color=INK, weight="bold")
    ax.text(207, 132, "Nitrogen at 1365", size=12, color=INK, weight="bold")
    ax.text(457, 132, "Avoided at 1374 (kg/yr)", size=12, color=INK, weight="bold")
    ax.text(207, 152, "Share of eligible mass in contact", size=9, color=MUTED)
    for x, pol in zip((530, 632, 764), POLLUTANTS):
        ax.text(x, 152, pol, size=9, ha="right", color=MUTED)
    for i, (case, label) in enumerate(CASES.items()):
        y = 175 + 30 * i
        ax.hlines(y - 15, 36, 764, color=PALE, lw=.8)
        ax.text(36, y + 4, label, color=INK, weight="bold")
        mass = nitrogen.loc[case]
        share = mass.exposed_kg_yr / mass.design_kg_yr
        ax.barh(y, 136, left=207, height=11, color=PALE)
        ax.barh(y, 136 * share, left=207, height=11, color=TEAL)
        ax.text(410, y + 4, f"{share:.1%}", ha="right", color=TEAL, weight="bold")
        for x, pol in zip((530, 632, 764), POLLUTANTS):
            ax.text(x, y + 4, _kg(avoided.at[case, pol]), color=INK, ha="right", size=11)
    ax.text(36, 357, "Only surface and shallow loads can enter the wetland. Deep flow receives no removal credit.",
            color=INK, weight="bold", size=11)
    ax.text(36, 378, "The experiment assumes 40% removal of each pollutant in the contacting mass. Bypassed mass continues downstream.",
            color=MUTED)
    ax.text(36, 404, "Fixed half, positive beta and zero or partial each target 50% contact. Positive beta never gives zero.\n"
            "Zero or partial gives each route a 20% chance of zero. Positive draws average 62.5%. Both betas use concentration 12.\n"
            "The bars show realized shares by mass. When 1322 bypasses, every other contributing parcel has full contact.",
            color=MUTED, linespacing=1.4, va="top")
    ax.text(36, 461, "This illustrative simulation tests routing assumptions. It does not establish wetland performance or recommend a site.",
            color=RUST, size=10)
    return ax.figure


def write_wetland_report(folder):
    """Save two vector pages as a PDF and self-contained HTML file.

    Parameters
    ----------
    folder : pathlib.Path
        Directory containing the sites, outcomes and contact CSVs.
    """
    folder = Path(folder)
    sites, outcomes, contact = (pd.read_csv(folder / f"{name}.csv")
                                for name in ("sites", "outcomes", "contact"))
    inventory = pd.concat([outcomes.inventory_sha256, contact.inventory_sha256])
    if inventory.isna().any() or inventory.nunique() != 1:
        raise ValueError("Expected one shared wetland inventory")
    keys = ["landscape_id", "landscape_seed", "case", "pollutant"]
    expected = set(product(CASES, POLLUTANTS))
    samples = outcomes[keys[:2]].drop_duplicates()
    fields = ["wetland_ha", "contributing_ha", "design_kg_yr", "exposed_kg_yr", "bypassed_kg_yr"]
    if (samples.empty or samples.isna().any().any() or not samples.landscape_id.is_unique
            or not samples.landscape_seed.is_unique
            or contact.duplicated(keys).any() or outcomes.duplicated(keys + ["location"]).any()
            or set(contact[keys[2:]].itertuples(index=False, name=None)) != expected
            or len(contact) != len(samples) * len(expected)
            or len(outcomes) != len(contact) * len(POINTS)
            or set(outcomes.location) != set(POINTS)
            or not outcomes.set_index(keys).index.isin(contact.set_index(keys).index).all()
            or contact.wetland_ha.nunique() != 1 or contact.contributing_ha.nunique() != 1
            or not np.isfinite(contact[fields]).all().all()
            or (contact[fields] < 0).any().any()
            or not (contact[contact.pollutant == "TN"].design_kg_yr > 0).all()
            or not np.allclose(contact.exposed_kg_yr + contact.bypassed_kg_yr, contact.design_kg_yr)
            or outcomes.cost_usd.nunique() != 1
            or not np.isfinite(outcomes[["baseline_kg_yr", "scenario_kg_yr", "avoided_kg_yr", "cost_usd"]]).all().all()):
        raise ValueError("Expected a complete paired wetland experiment with fixed cost")
    links = sites.set_index("pid").pid_down.dropna().to_dict()
    if (len(sites) != len(POSITIONS) or set(sites.pid) != set(POSITIONS)
            or links != {1322: 1341, 1341: 1365, 1348: 1365, 1365: 1374, 1358: 1374, 1367: 1374}):
        raise ValueError("Expected the seven Fivemile parcels and their modeled links")
    html = ['<!doctype html><html lang="en"><meta charset="utf-8">',
            '<meta name="viewport" content="width=device-width,initial-scale=1">',
            '<title>East Fork wetland experiment</title>',
            '<style>body{background:#e6efee;margin:0 auto;max-width:1100px}'
            'svg{width:100%;height:auto;display:block;margin:1em auto}'
            'text{white-space:pre}@media screen{svg{min-width:800px}}'
            '@media print{@page{size:landscape}svg{break-after:page;margin:0}svg:last-child{break-after:auto}}'
            '</style><body>']
    with rc_context({"svg.fonttype": "none", "svg.hashsalt": "fivemile-wetland", "pdf.fonttype": 42}), \
            PdfPages(folder / "wetland.pdf", metadata={"CreationDate": None}) as pdf:
        for i, fig in enumerate((_routing(sites, outcomes, contact), _comparison(outcomes, contact))):
            pdf.savefig(fig)
            svg = StringIO()
            fig.savefig(svg, format="svg", metadata={"Date": None, "Title": ("Fivemile routing", "Contact cases")[i]})
            content = svg.getvalue()
            # Keep each inline SVG's clip paths and element IDs local to that page.
            html.append(content[content.index("<svg "):].replace('id="', f'id="p{i}-')
                        .replace('url(#', f'url(#p{i}-').replace('href="#', f'href="#p{i}-'))
    (folder / "index.html").write_text("\n".join([*html, "</body></html>"]), encoding="utf-8")
