"""Render paired practice comparisons from the Fivemile decision tables."""

from io import StringIO
from itertools import product
from pathlib import Path

from matplotlib import rc_context
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.figure import Figure
import numpy as np
import pandas as pd

from scripts.east_fork_pilot_plans import Design
from scripts.east_fork_wetland_report import INK, MUTED, PALE, RUST, TEAL, _kg


CASES = {"stochastic": "Reference", "combined": "+ Pathway variation",
         "clustered": "+ Local sharing", "susceptible": "+ Partial TP response"}
LIMITS = {"matched": "Same land", "budget": "Budget cap"}
POLLUTANTS = {"TN": "Total nitrogen", "TP": "Total phosphorus", "TSS": "Suspended solids"}
COLORS = {329: "#376aa1", 340: TEAL, 590: RUST}


def _page(number, title, subtitle):
    """Set up an unscaled vector page with coordinates in points.

    Parameters
    ----------
    number : int
        Page number.
    title, subtitle : str
        Main question and reading instructions.

    Returns
    -------
    matplotlib.axes.Axes
        Full page canvas.
    """
    fig = Figure(figsize=(840 / 72, 520 / 72), facecolor="white")
    ax = fig.add_axes([0, 0, 1, 1], xlim=(0, 840), ylim=(520, 0))
    ax.set_axis_off()
    ax.text(36, 31, "EAST FORK    /    FIVEMILE    /    PRACTICE CHOICE", color=TEAL, weight="bold")
    ax.text(804, 31, f"UNIFORM OFFERS    /    {number:02d}", color=MUTED, ha="right")
    ax.text(35, 65, title, size=21, weight="bold", color=INK)
    ax.text(36, 89, subtitle, size=11, color=MUTED)
    ax.hlines([107, 409], 36, 804, color=PALE)
    return ax


def _leaders(scores, design):
    """Compare the highest mean reduction with the frequency of outright wins.

    Parameters
    ----------
    scores : pandas.DataFrame
        Scores indexed by case, program, pollutant and practice.
    design : Design
        Funding case of the recorded output.

    Returns
    -------
    matplotlib.figure.Figure
        Leading practices for both enrollment constraints and each case.
    """
    ax = _page(1, "Which practice has the largest average reduction?",
               "Each code marks the practice with the highest mean. Its bar shows the share of paired draws it won outright.")
    for x, code, name in ((36, 329, "No-till"), (200, 340, "Cover crops"), (390, 590, "Nutrient management")):
        ax.text(x, 129, f"{code}   {name}", weight="bold", color=COLORS[code], size=11)
    count = scores.n.iloc[0]
    ax.text(804, 129, "1 paired draw per case" if count == 1 else f"{count:,} paired draws per case",
            ha="right", color=MUTED)
    for j, (case, title) in enumerate(CASES.items()):
        x = 226 + 151 * j
        ax.text(x, 160, title, color=INK, size=10, weight="bold")
        for i, (limit, pol) in enumerate(product(LIMITS, POLLUTANTS)):
            y = 188 + 34 * i + 17 * (i // 3)
            if j == 0:
                ax.hlines(y - 18, 36, 804, color=PALE)
                if i % 3 == 0:
                    ax.text(36, y + 3, LIMITS[limit], color=INK, weight="bold")
                ax.text(109, y + 3, f"{POLLUTANTS[pol]} ({pol})", color=MUTED, size=9)
            group = scores.loc[case, limit, pol]
            selected = group[group.choice]
            if len(selected) > 1:
                ax.text(x, y + 3, "Mean tie", color=MUTED)
                continue
            code = selected.index[0]
            share = selected.best.iloc[0]
            color = COLORS[code]
            ax.text(x, y + 3, str(code), color=color, weight="bold")
            ax.barh(y, 55, left=x + 31, height=9, color=PALE)
            ax.barh(y, 55 * share, left=x + 31, height=9, color=color)
            ax.text(x + 125, y + 3, f"{share:.1%}", ha="right", color=INK, size=9.5)
    choices = scores[scores.choice].reset_index().groupby(["limit", "pollutant"]).cps
    unique = choices.size().eq(len(CASES))
    changes = (unique & choices.nunique().gt(1)).sum()
    takeaway = (f"Moving left to right, the leader changes at least once in {changes} of {unique.sum()} comparisons without a mean tie."
                if unique.any() else "Every comparison has a mean tie in at least one case. No single leader resolves those ties.")
    ax.text(36, 434, takeaway, weight="bold", color=INK)
    ax.text(36, 458, "The reference varies field loads, treatment performance and failures. Next, vary flow pathways, then allow\n"
            "nearby fields to share load rates. Finally, limit the share of shallow phosphorus that nutrient management can affect.\n"
            f"{design.pricing_label}   /   ${design.public_budget_usd:,.2f} public cap"
            f"   /   {design.area_limit_acres:,} acres for matched land.",
            va="top", linespacing=1.55, color=MUTED)
    return ax.figure


def _contrasts(pairs):
    """Display the paired difference in total nitrogen reductions.

    Parameters
    ----------
    pairs : pandas.DataFrame
        Cover crop minus nutrient management contrasts by case and limit.

    Returns
    -------
    matplotlib.figure.Figure
        Distribution, reversals and Monte Carlo precision of the contrast.
    """
    ax = _page(2, "When do cover crops avoid more nitrogen?",
               "Cover crops (340) minus nutrient management (590), in kg of nitrogen avoided per year. Positive favors cover crops.")
    values = pairs[["mean", "p05", "p95"]].to_numpy()
    # Use one scale across both constraints and leave room on both sides of zero.
    extent = max(1., abs(values).max())
    step = 10 ** int(np.floor(np.log10(extent)))
    lo, hi = np.ceil(np.maximum([-values.min(), values.max()], extent / 5) / step) * step
    scale = 260 / (lo + hi)
    zero = 220 + lo * scale
    ax.text(36, 135, "Case", color=INK, weight="bold")
    for x, label in ((220, f"−{lo:,.0f}"), (zero, "0"), (480, f"+{hi:,.0f}")):
        ax.text(x, 135, label, color=MUTED, ha="center")
        ax.vlines(x, 146, 391, color=MUTED if x == zero else PALE, lw=.8)
    for x, title in ((565, "Mean"), (640, "340 wins"), (722, "Reversals"), (804, "MC error")):
        ax.text(x, 135, title, color=INK, ha="right", weight="bold")
    for i, (limit, case) in enumerate(product(LIMITS, CASES)):
        row = pairs.loc[case, limit]
        y = 159 + 29 * i + 14 * (i // 4)
        if i == 4:
            ax.hlines(y - 21, 36, 804, color=PALE)
        if i % 4 == 0:
            ax.text(36, y + 3, LIMITS[limit], weight="bold", color=INK, size=9.5)
        ax.text(110, y + 3, CASES[case], size=9, color=MUTED)
        left, right, point = zero + scale * np.array([row.p05, row.p95, row["mean"]])
        color = TEAL if row["mean"] > 1e-9 else RUST if row["mean"] < -1e-9 else INK
        ax.hlines(y, left, right, color=MUTED, lw=2)
        ax.vlines([left, right], y - 4, y + 4, color=MUTED)
        ax.plot(point, y, "o", color=color, mec="white", ms=8)
        mark = "*" if row.blocks > 1 and not row.stable_sign else ""
        ax.text(565, y + 3, _kg(row["mean"]) + mark, color=color, weight="bold", ha="right")
        ax.text(640, y + 3, f"{row.win:.1%}", color=INK, ha="right")
        ax.text(722, y + 3, f"{row.strict_reversals / row.n:.1%}" if case != "stochastic" else "—", color=INK, ha="right")
        ax.text(804, y + 3, _kg(row.mcse_kg_yr) if row.blocks > 1 else "—", color=MUTED, ha="right")
    ax.text(36, 434, "Dots mark means. Lines span the 5th to 95th percentiles of paired differences.", color=INK, weight="bold")
    count = pairs.blocks.iloc[0]
    precision = ("One block cannot estimate Monte Carlo error. Repeat independently before judging the sign of a close comparison."
                 if count == 1 else f"Monte Carlo error is the standard error of the mean in kg/yr across {count:,} independent blocks.")
    caution = ("* Block means differ in sign or include a tie. Small samples cannot establish a stable ranking."
               if count > 1 and not pairs.stable_sign.all() else
               "The percentile range describes simulated outcomes. It does not measure error in the mean.")
    ax.text(36, 458, "Reversals count opposite signs relative to the reference, divided by all draws. Ties count as neither wins nor reversals.\n"
            + precision + "\n" + caution, va="top", linespacing=1.55, color=MUTED)
    return ax.figure


def _loss(scores):
    """Show the cost in avoided mass of committing to one practice.

    Parameters
    ----------
    scores : pandas.DataFrame
        Indexed scores across the two uniform enrollment comparisons.

    Returns
    -------
    matplotlib.figure.Figure
        Final case choice, loss relative to hindsight and reference comparison.
    """
    ax = _page(3, "How much could one fixed choice miss?",
               "In the final case, compare the practice that leads on average with the best practice in each simulated draw.")
    headers = ((36, "Program"), (114, "Load"), (195, "Leader"), (285, "Mean"), (373, "Mean gap"),
               (459, "95th pct. gap"), (548, "Keep ref."), (629, "Changed"), (700, "Area"), (804, "Payment"))
    for x, title in headers:
        align = "left" if x < 195 else "right"
        ax.text(x, 136, title, color=INK, ha=align, weight="bold")
        if x >= 285:
            unit = "kg/yr" if x <= 548 else {629: "share", 700: "ha", 804: "USD"}[x]
            ax.text(x, 152, unit, color=MUTED, ha=align, size=9)
    for i, (limit, pol) in enumerate(product(LIMITS, POLLUTANTS)):
        group = scores.loc["susceptible", limit, pol]
        leaders = group[group.choice]
        row = leaders.iloc[0]
        unique = len(leaders) == 1
        y = 186 + 35 * i + 12 * (i // 3)
        ax.hlines(y - 20, 36, 804, color=PALE)
        if i % 3 == 0:
            ax.text(36, y, LIMITS[limit], color=INK, weight="bold")
        ax.text(114, y, pol, color=MUTED)
        ax.text(195, y, str(row.name) if unique else "Tie", color=COLORS[row.name] if unique else MUTED,
                ha="right", weight="bold")
        values = (_kg(row["mean"]), _kg(row.regret_kg_yr), _kg(row.p95_regret_kg_yr),
                  _kg(row.reference_loss_kg_yr) if pd.notna(row.reference_loss_kg_yr) else "—",
                  f"{row.change_rate:.1%}", f"{row.crop_ha:,.1f}", f"${row.public_usd:,.0f}")
        for (x, _), label in zip(headers[3:], values):
            ax.text(x, y, label if unique or x in (285, 548, 629) else "—", ha="right", color=INK)
    ax.text(36, 434, "The gap measures extra mass a different practice could have avoided with perfect hindsight.", color=INK, weight="bold")
    ax.text(36, 454, "Mean is annual avoided load. Gaps compare that fixed practice with the best in each draw. Keep ref. is the mean loss from\n"
            "keeping the reference leader. Changed counts draws with a different outright winner than the reference, divided by all draws.\n"
            "Dashes mark ambiguous choices. Area and public payments are averages. These illustrative results depend on the assumed inputs.",
            va="top", linespacing=1.55, color=MUTED)
    return ax.figure


def _variance(frame, blocks):
    """Average variance components over blocks before computing shares.

    Parameters
    ----------
    frame : pandas.DataFrame
        Per-block contributions from the framework's annual summaries.
    blocks : int
        Number of independent simulation blocks represented in the paired scores.

    Returns
    -------
    matplotlib.figure.Figure
        Shares of the observed variance and plan spread at a fixed landscape.
    """
    data = frame[(frame.case == "clustered") & (frame.rule == "uniform") & (frame.limit == "matched")
                 & frame.cps.isin([340, 590])]
    crossed = set(data.levels) != {1}
    names = {"between_inventories": "Plan"}
    if crossed:
        names.update(between_factor="Load map", between_response="Response",
                     factor_inventory_interaction="Map × plan", factor_response_interaction="Map × response",
                     response_inventory_interaction="Response × plan",
                     factor_response_inventory_interaction="Map × response × plan")
    else:
        names.update(between_parameter_sets="Parameter set", parameter_inventory_interaction="Parameters × plan")
    names["within_combination"] = "Within each combination"
    keys = ["cps", "pollutant", "block", "component"]
    cells = data.set_index(keys, verify_integrity=True).sort_index()
    if (set(cells.index) != set(product([340, 590], POLLUTANTS, range(1, blocks + 1), names))
            or not np.isfinite(data.variance).all() or (data.variance < 0).any()
            or data.levels.nunique() != 1 or data.levels.min() < 1):
        raise ValueError("Expected complete variance components for each block")
    ax = _page(4, "What explains the spread in annual reductions?",
               "Matched land with local sharing. Bars show each component’s share of the variance for one practice and pollutant.")
    for i, (key, label) in enumerate(names.items()):
        y = 177 + i * (24 if crossed else 48)
        ax.text(36, y + 3, label, color=INK)
        ax.hlines(y - (12 if crossed else 17), 36, 804, color=PALE)
    ax.text(36, 149, "Source of variation", color=MUTED, weight="bold")
    ax.text(36, 390, "Plan spread (kg/yr)", color=INK, weight="bold")
    for j, (code, pol) in enumerate(product([340, 590], POLLUTANTS)):
        x = 238 + 95 * j
        color = COLORS[code]
        if j % 3 == 0:
            title = "340   Cover crops" if code == 340 else "590   Nutrient management"
            ax.text(x + 132, 128, title, color=color, weight="bold", ha="center", size=11)
        ax.text(x + 37, 149, pol, ha="center", color=MUTED, weight="bold")
        group = cells.loc[code, pol]
        parts = group.variance.groupby(level="component").mean()
        total = parts.sum()
        for i, key in enumerate(names):
            y = 177 + i * (24 if crossed else 48)
            if total > 0:
                share = parts[key] / total
                ax.barh(y, 39, left=x, height=9, color=PALE)
                ax.barh(y, 39 * share, left=x, height=9, color=color)
                ax.text(x + 80, y + 3, f"{share:.1%}", ha="right", color=INK, size=9.5)
            else:
                ax.text(x + 37, y + 3, "—", ha="center", color=MUTED)
        # Average within-map variances before taking the square root. The
        # resulting standard deviation overlaps two shares already shown.
        spread = "—"
        if crossed and total > 0:
            sd = group.rms_within_factor_inventory_sd
            expected = parts["between_inventories"] + parts["factor_inventory_interaction"]
            if not np.isclose((sd ** 2).mean(), expected, atol=1e-7, rtol=1e-10):
                raise ValueError("Inconsistent within-map plan spread")
            spread = _kg(np.sqrt(expected))
        ax.text(x + 37, 390, spread, ha="center", weight="bold", color=color)
    ax.hlines(366, 36, 804, color=PALE)
    ax.vlines(514, 114, 399, color=PALE)
    note = ("Plan spread is the root mean square of plan standard deviations on fixed maps." if crossed
            else "One map per block cannot reveal variation between maps. We omit the plan spread.")
    ax.text(36, 434, note, color=INK, weight="bold")
    ax.text(36, 456, "Each share divides a component’s mean variance across blocks by the sum of those means. A dash marks an undefined\n"
            "share or unavailable spread. Interactions capture how effects vary together. An axis sampled once cannot reveal variation.\n"
            "Small samples can overstate differences between plans. These shares describe the simulated grid only.",
            color=MUTED, linespacing=1.55, va="top")
    return ax.figure


def _phosphorus(frame, scores, number):
    """Show the paired change in advantage as each assumption enters the study.

    Parameters
    ----------
    frame : pandas.DataFrame
        Contrasts and adjacent changes estimated on the same independent blocks.
    scores : pandas.DataFrame
        Indexed practice scores for the uniform offers.
    number : int
        Page number after any variance display.

    Returns
    -------
    matplotlib.figure.Figure
        Matched phosphorus comparisons with their Monte Carlo standard errors.
    """
    practices = {329: "No-till", 340: "Cover crops"}
    rows = frame[(frame.rule == "uniform") & (frame.limit == "matched") & (frame.pollutant == "TP")
                 & frame.left_cps.isin(practices) & (frame.right_cps == 590)]
    index = pd.MultiIndex.from_product([practices, CASES], names=["left_cps", "case"])
    rows = rows.set_index(list(index.names), verify_integrity=True).reindex(index)
    means = scores.xs(("matched", "TP"), level=("limit", "pollutant"))["mean"].unstack().reindex(CASES)
    expected = np.array([means[c] - means[590] for c in practices])
    blocks, count, profiles = scores.blocks.iloc[0], scores.n.iloc[0], rows.response_profiles.iloc[0]
    reference = index.get_level_values("case") == "stochastic"
    if (not rows.blocks.eq(blocks).all() or not rows.n.eq(count).all()
            or not rows.response_profiles.eq(profiles).all() or not blocks <= profiles <= count
            or profiles % blocks or count % profiles
            or rows.previous.fillna("").tolist() != ["", *list(CASES)[:-1]] * len(practices)
            or not np.allclose(rows["mean"], expected.ravel(), atol=1e-7, rtol=1e-10)
            or not rows.step_kg_yr[reference].isna().all()
            or not np.allclose(rows.step_kg_yr[~reference], np.diff(expected).ravel(), atol=1e-7, rtol=1e-10)):
        raise ValueError("Paired phosphorus differences or changes disagree with practice scores")
    for name in ("mcse_kg_yr", "step_mcse_kg_yr", "loo_min_kg_yr", "loo_max_kg_yr"):
        required = rows.blocks.gt(1)
        if name == "step_mcse_kg_yr":
            required &= ~reference
        if (not np.isfinite(rows[name][required]).all() or not rows[name][~required].isna().all()
                or ("mcse" in name and rows[name].lt(0).any())):
            raise ValueError(f"Invalid phosphorus precision in {name}")
    if (rows.loo_min_kg_yr > rows.loo_max_kg_yr).any():
        raise ValueError("Invalid phosphorus precision range")

    ax = _page(number, "How sensitive is the phosphorus comparison?",
               "Same land, kg TP avoided per year. Positive differences favor the named practice over nutrient management (590).")
    ax.text(36, 129, "Practice and case", color=INK, weight="bold")
    ax.hlines(273, 36, 804, color=PALE)
    ax.vlines(493, 114, 400, color=PALE)
    panels = (("Mean difference", "mean", "mcse_kg_yr"), ("Change from prior case", "step_kg_yr", "step_mcse_kg_yr"))
    # Compare both the magnitude of the advantage and its change on the same scale.
    span = max((rows[value].abs() + rows[se].fillna(0)).max() for _, value, se in panels)
    extent = np.ceil(max(1., span))
    scale = 90 / extent
    for j, (title, estimate, error) in enumerate(panels):
        center, end = 267 + 329 * j, 475 + 329 * j
        ax.text(center, 129, title, color=INK, weight="bold", ha="center")
        ax.text(end, 129, "Estimate ± SE" if blocks > 1 else "Estimate", color=INK, weight="bold", ha="right")
        for sign in (-1, 0, 1):
            x = center + 90 * sign
            ax.text(x, 148, f"{sign * extent:,.0f}", color=MUTED, ha="center", size=9)
            ax.vlines(x, 155, 400, color=PALE if sign else MUTED, lw=.8)
        for i, ((code, case), row) in enumerate(rows.iterrows()):
            y = 182 + 25 * i + 31 * (i // len(CASES))
            if not j:
                if case == "stochastic":
                    ax.text(36, y - 20, f"{code}   {practices[code]}", color=COLORS[code], weight="bold")
                ax.text(36, y + 3, CASES[case], color=MUTED, size=9.5)
            if pd.isna(row[estimate]):
                ax.text(end, y + 3, "—", ha="right", color=MUTED)
                continue
            x = center + scale * row[estimate]
            color = COLORS[code] if row[estimate] > 1e-9 else RUST if row[estimate] < -1e-9 else INK
            label = _kg(row[estimate])
            if blocks > 1:
                radius = scale * row[error]
                ax.hlines(y, x - radius, x + radius, color=color, lw=2)
                ax.vlines([x - radius, x + radius], y - 4, y + 4, color=color)
                label += " ± " + _kg(row[error])
                if not j and row.loo_min_kg_yr <= 1e-9 and row.loo_max_kg_yr >= -1e-9:
                    label += "*"
            ax.plot(x, y, "o", color=color, mec="white", ms=7)
            ax.text(end, y + 3, label, ha="right", color=color, weight="bold", size=9.5)
    ax.text(36, 434, f"Paired draws per case    {count:,}          Response profiles    {profiles:,}"
            f"          Independent blocks    {blocks:,}", color=INK, weight="bold")
    note = ("Lines span one Monte Carlo standard error (SE) on each side. An asterisk means that omitting one block can\n"
            "change the sign or give a tie. Agreement alone cannot establish a reliable ranking."
            if blocks > 1 else "One block cannot estimate simulation error or test the effect of omitting a block.")
    ax.text(36, 456, "Changes use the same draws in adjacent cases. A positive change shifts the comparison toward the named practice.\n"
            + note, va="top", color=MUTED, linespacing=1.55)
    return ax.figure


def write_decision_report(folder, design=Design()):
    """Render linked vector pages from paired scores, differences and variance.

    Parameters
    ----------
    folder : pathlib.Path
        Destination containing the experiment tables.
    design : Design
        Program assumptions for this run or saved review.
    """
    folder = Path(folder)
    scores, pairs = (pd.read_csv(folder / f"{name}.csv") for name in ("scores", "pairs"))
    scores = scores[(scores.rule == "uniform") & scores.limit.isin(LIMITS)].set_index(
        ["case", "limit", "pollutant", "cps"], verify_integrity=True).sort_index()
    pairs = pairs[(pairs.rule == "uniform") & pairs.limit.isin(LIMITS) & (pairs.pollutant == "TN")
                  & (pairs.left_cps == 340) & (pairs.right_cps == 590)].set_index(
                      ["case", "limit"], verify_integrity=True).sort_index()
    if (set(scores.index) != set(product(CASES, LIMITS, POLLUTANTS, COLORS))
            or set(pairs.index) != set(product(CASES, LIMITS))
            or scores.choice.dtype.kind != "b" or not scores.groupby(level=[0, 1, 2]).choice.any().all()
            or not np.isfinite(scores[["mean", "crop_ha", "public_usd", "regret_kg_yr", "p95_regret_kg_yr"]]).all().all()
            or not scores.change_rate.between(0, 1).all()
            or not scores.best.between(0, 1).all() or not pairs.win.between(0, 1).all()
            or (pairs.p05 > pairs.p95).any() or not np.isfinite(pairs[["mean", "p05", "p95"]]).all().all()
            or pairs.n.nunique() != 1 or not scores.n.eq(pairs.n.iloc[0]).all()
            or pairs.blocks.nunique() != 1 or not (pairs.n >= pairs.blocks).all()
            or (pairs.blocks < 1).any() or not pairs.strict_reversals.between(0, pairs.n).all()
            or not np.isfinite(pairs.mcse_kg_yr[pairs.blocks > 1]).all()
            or pairs.stable_sign[pairs.blocks > 1].isna().any()):
        raise ValueError("Incomplete or invalid paired Fivemile results")
    means = scores.xs("TN", level="pollutant")["mean"].unstack()
    if not np.allclose(pairs["mean"], (means[340] - means[590]).reindex(pairs.index), atol=1e-7, rtol=1e-10):
        raise ValueError("Paired nitrogen differences disagree with practice scores")
    pages = [_leaders(scores, design), _contrasts(pairs), _loss(scores)]
    links = []
    if (folder / "variance.csv").is_file():
        pages.append(_variance(pd.read_csv(folder / "variance.csv"), pairs.blocks.iloc[0]))
        links.append('<a href="variance.csv">Variance</a>')
    if (folder / "precision.csv").is_file():
        pages.append(_phosphorus(pd.read_csv(folder / "precision.csv"), scores, len(pages) + 1))
        links.append('<a href="precision.csv">Precision</a>')
        for name, label in (("block_pairs", "Blocks"), ("response_pairs", "Response profiles")):
            if (folder / f"{name}.csv").is_file():
                links.append(f'<a href="{name}.csv">{label}</a>')
    if (folder / "enrollment.csv").is_file():
        links.append('<a href="enrollment.csv">Enrollment</a>')
    html = ['<!doctype html><html lang="en"><meta charset="utf-8"><title>Fivemile practice choice</title>',
            '<meta name="viewport" content="width=device-width, initial-scale=1">',
            '<style>body{background:#e6efee;max-width:1120px;margin:0 auto;font:16px sans-serif}'
            'nav{display:flex;gap:20px;flex-wrap:wrap;padding:1em}a{color:#163747}'
            'svg{width:100%;display:block;margin-bottom:1em}text{white-space:pre}'
            '@media screen{svg{min-width:840px}}@media print{@page{size:landscape}'
            'nav{display:none}svg{break-after:page}svg:last-child{break-after:auto}}</style><body>',
            '<nav><a href="decisions.pdf">PDF</a><a href="scores.csv">Practice scores</a>'
            '<a href="pairs.csv">Paired differences</a><a href="evaluations.csv">Evaluations</a>'
            + "".join(links) + '</nav>']
    with rc_context({"svg.fonttype": "none", "svg.hashsalt": "fivemile-choices", "pdf.fonttype": 42}), \
            PdfPages(folder / "decisions.pdf", metadata={"CreationDate": None}) as pdf:
        for i, fig in enumerate(pages):
            pdf.savefig(fig)
            svg = StringIO()
            fig.savefig(svg, format="svg", metadata={"Date": None})
            s = svg.getvalue()
            html.append(s[s.index("<svg "):].replace('id="', f'id="p{i}-')
                        .replace('url(#', f'url(#p{i}-').replace('href="#', f'href="#p{i}-'))
    (folder / "index.html").write_text("\n".join([*html, "</body></html>"]), encoding="utf-8")
