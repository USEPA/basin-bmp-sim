"""Plot matched annual reductions and the funding limit for the East Fork practice study."""

from matplotlib import rc_context
from matplotlib.figure import Figure
from matplotlib.lines import Line2D


def draw_practices(results, path, payment_schedule):
    """Compare three treatment assumptions and show the effect of a public spending limit.

    Parameters
    ----------
    results : dict
        Matched outcomes, price and budget tables.
    path : pathlib.Path
        Destination for the vector graphic.
    payment_schedule : str
        Selected FY2025 payment list.
    """
    ink, muted, teal, gold, blue = "#142f3c", "#45606a", "#007166", "#ad481d", "#486187"
    practices = [("329", "No-till", blue), ("340", "Cover crops", teal), ("590", "Nutrient management", gold)]
    frame = results["benefits"]
    tn = frame[frame.pollutant == "TN"].pivot(index="response", columns="cps", values="avoided_kg_yr")
    area = frame.crop_ha.iloc[0]
    fig = Figure(figsize=(12, 7.55), facecolor="white")
    fig.text(.054, .939, "EAST FORK LITTLE MIAMI RIVER     /     MATCHED CROP STUDIES", color=teal,
             weight="bold", size=10)
    fig.text(.052, .869, "Which practice avoids more nitrogen?", color=ink, weight="bold", size=23)
    fig.text(.054, .812, f"All three plans treat the same {area:,.1f} hectares. "
             "Changing the assumed response changes the ranking.", color=muted, size=12)
    handles = [Line2D([], [], color=c, label=label, lw=7) for _, label, c in practices]
    fig.legend(handles=handles, loc="center left", bbox_to_anchor=(.045, .749), ncol=3,
               frameon=False, labelcolor=ink, fontsize=11, handlelength=1.25)

    for j, (key, title) in enumerate([("control", "All control pathways"), ("surface_only", "Control surface only"),
                                      ("plet_surface", "PLET surface rates")]):
        start = .054 + j * .308
        fig.text(start, .674, title, weight="bold", color=ink, size=12)
        ax = fig.add_axes([start, .449, .268, .191])
        for i, (code, _, color) in enumerate(practices):
            value = tn.at[key, code]
            ax.barh(2-i, value, color=color, height=.57)
            ax.text(value + 42, 2-i, f"{value:,.0f}", va="center", color=color, size=11, weight="bold")
        ax.set(xlim=(0, 1870), ylim=(-.55, 2.55))
        ax.set_axis_off()
    fig.text(.054, .406, "Annual total nitrogen avoided at the field edge (kg/yr)     •     Same scale in every panel",
             color=muted, size=10)
    fig.add_artist(Line2D([.054, .945], [.37, .37], lw=1, color="#cfdbdc", transform=fig.transFigure))

    steps = results["prefixes"]
    control = steps[(steps.response == "control") & (steps.public_usd <= 20000)]
    current = control.groupby("cps").last()
    fig.text(.054, .31, "With a $20,000 public budget", weight="bold", color=ink, size=14)
    label = payment_schedule.replace("_", " ").replace("hu", "HU")
    fig.text(.054, .264, f"FY2025 Ohio EQIP · {label} · Original responses and saved field order",
             size=10.5, color=muted)
    for i, (code, label, color) in enumerate(practices):
        x, row = .054 + i * .308, current.loc[code]
        fig.text(x, .197, label, color=color, size=11, weight="bold")
        fig.text(x, .146, f"${row.public_usd:,.0f}    /    {int(row['count'])} units    /    {row.TN:,.0f} kg N",
                 color=ink, size=11)
    fig.text(.054, .065, "Illustrative field responses. Actual eligibility, prior management and local losses "
             "remain uncertain. See D18–D23 and S18, S45–S46.", color=muted, size=9.1)
    with rc_context({"svg.fonttype": "none", "svg.hashsalt": "east-fork-practices"}):
        fig.savefig(path, format="svg", metadata={"Date": None, "Title": "Matched East Fork practice comparisons"})
