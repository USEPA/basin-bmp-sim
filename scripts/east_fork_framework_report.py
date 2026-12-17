"""Present retained annual results without evaluating a model or estimating new effects."""

from base64 import b64encode
import csv
from html import escape
from itertools import product
from pathlib import Path

import geopandas as gpd
from matplotlib import rc_context
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.figure import Figure
from matplotlib.patches import Patch
from matplotlib.ticker import StrMethodFormatter
from mpl_toolkits.axes_grid1.anchored_artists import AnchoredSizeBar
import numpy as np
import pandas as pd

from scripts.east_fork_pilot_plans import Design
from scripts.east_fork_sensitivity_figures import sensitivity_plates


PRACTICES = {329: "No-till", 340: "Cover crops", 590: "Nutrient management"}
POLLUTANTS = {"TN": "Total nitrogen", "TP": "Total phosphorus", "TSS": "Suspended solids"}
RULES = {"uniform": "Equal chance per unit", "area": "Crop area", "drainage": "Crop and drainage area"}
LIMITS = {"budget": "Common public cap", "matched": "Same land", "prior": "Cap with prior use"}
CASES = {"fixed": "Uniform rates", "loads": "Persistent field loads", "stochastic": "Loads and performance",
         "paths_uniform": "Uniform rates, wide pathway variation",
         "paths_narrow": "Field rates, narrow pathway variation",
         "paths_wide": "Field rates, wide pathway variation",
         "neighborhood": "Partial sharing within 1 km cells", "regional": "One rate per region and pollutant"}
CONTACT_LABELS = {"none": "No contact", "half": "Half", "beta": "Variable",
                  "mixture": "Zero or partial", "full": "Full contact"}
STEPS = {"statistical": "Statistical", "statistical_surface": "Surface only",
         "plet_surface": "PLET coefficients", "plet_rusle": "PLET/RUSLE"}
INK, TEAL, RUST = "#163747", "#007569", "#ad4e24"
COLORS = {329: "#376aa1", 340: TEAL, 590: RUST}


def _check(summary, models):
    """Require all physical alternatives and complete, finite reported outcomes.

    Parameters
    ----------
    summary : pandas.DataFrame
        Fivemile outcome summaries with evaluation counts and percentiles.
    models : pandas.DataFrame
        Whole-host reductions by formulation step, pollutant and practice.
    """
    keys = ["case", "pollutant", "rule", "limit", "cps"]
    expected = {key for key in product(CASES, POLLUTANTS, RULES, LIMITS, PRACTICES)
                if key[-2:] != ("prior", 590)}
    if len(summary) != len(expected) or set(summary[keys].itertuples(index=False, name=None)) != expected:
        raise ValueError("Missing, duplicate or unknown Fivemile alternative")
    if not np.isfinite(summary[["mean", "p05", "p50", "p95", "crop_ha", "public_usd"]]).all().all():
        raise ValueError("Nonfinite Fivemile result")
    if not (summary.p05.le(summary.p50) & summary.p50.le(summary.p95)).all():
        raise ValueError("Unordered Fivemile percentiles")
    dimensions = ["inventories", "landscapes", "responses", "replicates"]
    if (not np.isfinite(summary[dimensions]).all().all() or (summary[dimensions] < 1).any().any()
            or not summary[dimensions].prod(axis=1).eq(summary.n).all()
            or not (summary.landscapes * summary.responses).eq(summary.parameter_sets).all()
            or summary.inventories.nunique() != 1
            or summary[summary.case != "fixed"].landscapes.nunique() != 1
            or summary.groupby("case")[dimensions].nunique().gt(1).any().any()):
        raise ValueError("Inconsistent Fivemile evaluation counts")
    index = models[["case", "pollutant", "cps"]]
    expected = set(product(STEPS, POLLUTANTS, PRACTICES))
    if (len(index) != len(expected) or set(index.itertuples(index=False, name=None)) != expected
            or not np.isfinite(models.reduction_kg_yr).all()):
        raise ValueError("Incomplete or invalid whole-host comparison")


def _plate(number, title, subtitle, note):
    """Use a shared layout for the standalone vector plates.

    Parameters
    ----------
    number : int
        Page position in the PDF.
    title, subtitle, note : str
        Heading, scope and interpretation for this comparison.

    Returns
    -------
    matplotlib.figure.Figure
        Canvas with the common heading and footer.
    """
    fig = Figure(figsize=(11, 6.6), facecolor="white")
    fig.text(.045, .93, f"EAST FORK    /    OHIO                                  {number:02d}    /    09",
             color=TEAL, size=11, weight="bold")
    fig.text(.045, .844, title, size=20, weight="bold")
    fig.text(.045, .787, subtitle, size=11)
    fig.text(.045, .052, note, size=10, linespacing=1.55)
    return fig


def _benefits(summary, case, number):
    """Plot the reported means and empirical quantiles, including any increases.

    Parameters
    ----------
    summary : pandas.DataFrame
        All Fivemile outcomes used to set common scales across cases.
    case : str
        Scientific case shown on this plate.
    number : int
        Page position in the PDF.

    Returns
    -------
    matplotlib.figure.Figure
        Annual reductions by practice, pollutant and enrollment constraint.
    """
    rows = summary[(summary.rule == "uniform") & (summary.limit != "prior")
                   & summary.case.isin(["fixed", "loads", "stochastic"])]
    selected = rows[rows.case == case].set_index(["limit", "pollutant", "cps"])
    sample = selected.iloc[0]
    fig = _plate(number, CASES[case] + "  /  Annual reduction at the crop source",
                 f"Uniform offers   /   {int(sample.n):,} evaluations per strategy   /   kg avoided per year",
                 "Dots give means. Lines span the 5th to 95th percentiles of simulated outcomes. Negative values mean more export.\n"
                 "Each pollutant has its own scale, held constant across constraints and the three reference studies.")
    axes = fig.subplots(2, 3)
    fig.subplots_adjust(left=.235, right=.966, top=.651, bottom=.22, wspace=.23, hspace=.55)
    for i, limit in enumerate(("matched", "budget")):
        fig.text(.045, (.683, .421)[i], LIMITS[limit], size=11, weight="bold", color=TEAL)
        for j, (pol, label) in enumerate(POLLUTANTS.items()):
            ax = axes[i, j]
            if i == 0:
                ax.set_title(label, weight="bold", size=12, pad=16)
            values = rows.loc[rows.pollutant == pol, ["p05", "p95", "mean"]].to_numpy()
            lo, hi = min(0., values.min()), max(0., values.max())
            pad = .07 * (hi - lo or 1.)
            ax.set_xlim(lo - pad, hi + pad)
            ax.set(yticks=[2, 1, 0], yticklabels=list(PRACTICES.values()) if j == 0 else [""] * 3, ylim=(-.5, 2.5))
            ax.locator_params(axis="x", nbins=3)
            ax.xaxis.set_major_formatter(StrMethodFormatter("{x:,.1f}" if hi - lo < 10 else "{x:,.0f}"))
            ax.tick_params(axis="x", labelsize=9)
            ax.grid(axis="x", color="#dae5e6")
            ax.axvline(0, lw=.9, color="#9eb5bb")
            for k, code in enumerate(PRACTICES):
                row = selected.loc[(limit, pol, code)]
                ax.hlines(2 - k, row.p05, row.p95, lw=2.2, color=COLORS[code])
                ax.scatter(row["mean"], 2 - k, s=63, color=COLORS[code], edgecolors="white", zorder=3)
    return fig


def _area(summary):
    """Compare the mean hectares enrolled under each offer and funding rule.

    Parameters
    ----------
    summary : pandas.DataFrame
        Fivemile outcomes including enrolled hectares per strategy.

    Returns
    -------
    matplotlib.figure.Figure
        Mean enrolled areas for the common physical inventories.
    """
    fig = _plate(6, "How much land does the program reach?",
                 "Fivemile Creek   /   Mean hectares per plan   /   Same inventories in all eight studies",
                 "All units in a selected plan receive one practice. The prior-use screen excludes simulated existing participants.\n"
                 "No equivalent prior-use proxy is available for nutrient management. Its missing bar is intentional.")
    rows = summary[(summary.case == "fixed") & (summary.pollutant == "TN")]
    axes = fig.subplots(1, 3, sharex=True)
    fig.subplots_adjust(left=.235, right=.961, top=.663, bottom=.216, wspace=.20)
    for j, (ax, limit) in enumerate(zip(axes, ("matched", "budget", "prior"))):
        ax.set_title(LIMITS[limit], size=11, weight="bold", pad=10)
        ax.set(yticks=[2, 1, 0], yticklabels=list(RULES.values()) if j == 0 else [""] * 3, ylim=(-.52, 2.52))
        for row in rows[rows.limit == limit].itertuples():
            y = 2 - list(RULES).index(row.rule) + .21 * (1 - list(PRACTICES).index(row.cps))
            ax.barh(y, row.crop_ha, height=.163, color=COLORS[row.cps])
        ax.set_xlim(0, max(1., rows.crop_ha.max() * 1.06))
        ax.locator_params(axis="x", nbins=3)
        ax.xaxis.set_major_formatter(StrMethodFormatter("{x:,.0f}"))
        ax.grid(axis="x", color="#dae5e6")
    fig.legend([Patch(color=COLORS[code]) for code in PRACTICES], list(PRACTICES.values()),
               loc="lower left", bbox_to_anchor=(.035, .709), ncol=3, frameon=False)
    return fig


def _comparison(models):
    """Keep the absolute whole-host changes legible across very different load scales.

    Parameters
    ----------
    models : pandas.DataFrame
        Deterministic whole-host reductions in kg per year.

    Returns
    -------
    matplotlib.figure.Figure
        Formulation comparison with leading practices highlighted.
    """
    fig = _plate(7, "Does the formulation change the leading practice?",
                 "Ten whole East Fork hosts   /   Fixed treatment plans   /   kg avoided per year",
                 "Bold values identify the largest reduction on each row. Read downward within each pollutant to change one assumption.\n"
                 "The last row uses native PLET/RUSLE sources with unit erosion delivery. These hosts differ from the Fivemile crop units.")
    values = models.set_index(["pollutant", "case", "cps"]).reduction_kg_yr
    columns = (.043, .178, .543, .716, .947)
    for j, title in enumerate(["Pollutant", "Model step", *PRACTICES.values()]):
        fig.text(columns[j], .706, title, ha="left" if j < 2 else "right", size=10.5, weight="bold", color=TEAL)
    for i, pol in enumerate(POLLUTANTS):
        for j, (case, label) in enumerate(STEPS.items()):
            y = .651 - i * .175 - j * .037
            if j == 0:
                fig.text(columns[0], y, pol, weight="bold", size=11)
            fig.text(columns[1], y, label, size=10)
            row = [values.at[(pol, case, code)] for code in PRACTICES]
            for x, value in zip(columns[2:], row):
                leader = max(row) - value <= 1e-9
                fig.text(x, y, f"{value:,.2f}", ha="right", size=10.5, color=TEAL if leader else INK,
                         weight="bold" if leader else "normal")
    return fig


def _field_map(pilot, seed):
    """Show the same simulated nitrogen map as rates and as total source mass.

    Parameters
    ----------
    pilot : pathlib.Path
        Completed pilot with the original projected geometry and diagnostic rows.
    seed : str
        First predeclared map, identified without consulting any outcome.

    Returns
    -------
    matplotlib.figure.Figure
        Two views of the same screened units using field-specific quintiles.
    """
    fields = gpd.read_file(pilot / "fields.gpkg", layer="fields")
    if fields.crs.to_epsg() != 32617:
        raise ValueError("Expected Fivemile units in UTM zone 17N")
    fields = fields.set_index(fields.pid.astype(str), verify_integrity=True)
    background = pd.read_csv(pilot / "background_pathways.csv.gz", dtype={"landscape_seed": str, "pid": str})
    selected = background[(background.pollutant == "TN") & (background.landscape_seed == seed)]
    sources = selected.groupby("pid")[["load_rate_kg_ha_yr", "mass_kg_yr"]].sum()
    if set(sources.index) != set(fields.index) or not np.isfinite(sources).all().all():
        raise ValueError("Incomplete Fivemile nitrogen map")
    fig = _plate(2, "Does a high loading rate mean a large load?",
                 f"Illustrative map 1   /   {len(fields):,} crop units   /   Total nitrogen before treatment",
                 "Colors rank units within each panel. Mass depends on both the rate and cropped area. White space lies outside the screen.\n"
                 "These rates are random draws. They do not identify observed high-loss fields or guide enrollment.")
    colors = ["#d5ebe6", "#86c6b8", "#358f8a", "#23566a", "#ab481a"]
    axes = fig.subplots(1, 2)
    fig.subplots_adjust(left=.06, right=.94, bottom=.215, top=.675, wspace=.18)
    for ax, key, label in zip(axes, sources, ("Rate per hectare  ·  kg/ha/yr", "Mass per unit  ·  kg/yr")):
        values = sources.loc[fields.index, key]
        ranks = np.ceil(5 * values.rank(pct=True)).astype(int) - 1
        fields.plot(ax=ax, color=[colors[j] for j in ranks], linewidth=.1, edgecolor=INK, rasterized=True)
        ax.set_title(label, color=INK, size=12, weight="bold", pad=10)
        ax.set_axis_off()
        ax.text(.025, .88, "N\n▲", transform=ax.transAxes, ha="center", color=INK, fontsize=9)
        ax.add_artist(AnchoredSizeBar(ax.transData, 2000, "2 km", loc="lower right",
                                     color=INK, size_vertical=50, frameon=False, sep=3))
    fig.legend([Patch(color=c) for c in colors], ["Lowest 20%", "20–40%", "40–60%", "60–80%", "Highest 20%"],
               ncol=5, loc="center", bbox_to_anchor=(.5, .157), frameon=False, fontsize=10)
    return fig


def _exposure(tp, contact):
    """Compare retained model output for the two isolated exposure sensitivities.

    Parameters
    ----------
    tp : pandas.DataFrame
        Three paired nutrient management results per plan and map.
    contact : pandas.DataFrame
        Waterway surface TSS balances by contact assumption and map.

    Returns
    -------
    matplotlib.figure.Figure
        Means and empirical intervals, with separate scales and denominators.
    """
    fig = _plate(5, "How much pollutant can the practice affect?",
                 "Hypothetical exposure tests   /   Annual reduction in kg   /   No placement failures",
                 "Dots show means. Lines span the 5th to 95th percentiles. Zero susceptible shallow TP still allows other pathway effects.\n"
                 "Half, variable and zero-or-partial contact have equal expected contact. The realized averages can differ on a few maps.")
    panels = [
        ("Nutrient management  ·  TP", [("No extra rule", tp.nominal_tp_avoided_kg_yr),
                                         ("Half susceptible", tp.half_tp_avoided_kg_yr),
                                         ("Zero or partial", tp.susceptible_tp_avoided_kg_yr)]),
        ("One waterway  ·  TSS", [(label, contact.loc[contact.case == case, "removed_kg_yr"])
                                  for case, label in CONTACT_LABELS.items()]),
    ]
    for i, (label, rows) in enumerate(panels):
        ax = fig.add_axes([.19 + i * .46, .25, .30, .398])
        ax.set_title(label, weight="bold", size=12, pad=15)
        ax.set(yticks=range(len(rows)), yticklabels=[r[0] for r in rows], ylim=(len(rows) - .4, -.6))
        ax.grid(axis="x", color="#dae5e6")
        ax.axvline(0., lw=.9, color="#9eb5bb")
        ax.locator_params(axis="x", nbins=4)
        for j, (_, values) in enumerate(rows):
            lo, hi = np.percentile(values, [5, 95])
            ax.hlines(j, lo, hi, color=TEAL, linewidth=2.6)
            ax.scatter(values.mean(), j, color=RUST, s=65, edgecolors="white", zorder=3)
    return fig


def _figures(folder, summary, models, tp, contact):
    """Save editable vectors, a multipage PDF, and inline copies for offline reading.

    Parameters
    ----------
    folder : pathlib.Path
        New directory for the figure files.
    summary, models : pandas.DataFrame
        Fivemile outcomes and the separate whole-host comparison.
    tp, contact : pandas.DataFrame
        Nutrient and sediment exposure balances.

    Returns
    -------
    dict
        SVG data URLs keyed by figure name.
    """
    folder.mkdir()
    style = {"svg.fonttype": "none", "svg.hashsalt": "fivemile", "pdf.fonttype": 42,
             "font.family": "DejaVu Sans", "text.color": INK, "xtick.color": INK, "ytick.color": INK,
             "axes.titlecolor": INK, "axes.axisbelow": True, "xtick.major.size": 0, "ytick.major.size": 0,
             **{f"axes.spines.{edge}": False for edge in ("left", "right", "top", "bottom")}}
    images = {}
    with rc_context(style), PdfPages(folder / "east_fork.pdf", metadata={"CreationDate": None}) as pdf:
        seed = tp.loc[tp.landscape_id == 1, "landscape_seed"].iloc[0]
        plates = [("fixed", _benefits(summary, "fixed", 1)), ("fields", _field_map(folder.parent / "pilot", seed)),
                  ("loads", _benefits(summary, "loads", 3)), ("stochastic", _benefits(summary, "stochastic", 4)),
                  ("exposure", _exposure(tp, contact)),
                  ("area", _area(summary)), ("models", _comparison(models))]
        plates.extend(sensitivity_plates(folder.parent / "pilot", _plate))
        for name, fig in plates:
            path = folder / f"{name}.svg"
            fig.savefig(path, metadata={"Date": None}, dpi=180)
            pdf.savefig(fig)
            images[name] = "data:image/svg+xml;base64," + b64encode(path.read_bytes()).decode("ascii")
            fig.clear()
    return images


def _sources():
    """Link a small, relevant set of references from the checked East Fork source guide.

    Yields
    ------
    str
        HTML list item with a source identifier, link and locator.
    """
    guide = Path(__file__).resolve().parents[1] / "examples/east_fork/evidence/source_guide.csv"
    ids = {"S01", "S15", "S21", "S29", "S31", "S32", "S42", "S45", "S46", "S54"}
    with guide.open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            if row["id"] in ids:
                if not row["url"].startswith("https://"):
                    raise ValueError("Expected a public HTTPS source")
                yield (f'<li><b>{row["id"]}</b> · <a href="{escape(row["url"])}">{escape(row["resource"])}</a>'
                       f'<br>{escape(row["locator"])}</li>')


def _explorer(summary):
    """Render all values as plain text, with offline filters to select each comparison.

    Parameters
    ----------
    summary : pandas.DataFrame
        Validated Fivemile summaries for all study arms.

    Returns
    -------
    str
        Filter controls and the corresponding comparison tables in HTML.
    """
    def select(title, options):
        """Build a labeled filter using the declared order of its options.

        Parameters
        ----------
        title : str
            Visible field label.
        options : dict
            Display labels indexed by their summary keys.

        Returns
        -------
        str
            HTML select element inside its label.
        """
        choices = "".join(f'<option value="{key}">{label}</option>' for key, label in options.items())
        return f'<label>{title}<select>{choices}</select></label>'

    controls = (select("Scientific inputs", CASES) + select("Pollutant", POLLUTANTS)
                + select("Offer order", RULES) + select("Constraint", LIMITS))
    groups = []
    for (case, pol, rule, limit), table in summary.groupby(["case", "pollutant", "rule", "limit"]):
        body = "".join(
            f'<tr><th scope="row">{PRACTICES[r.cps]} · {r.cps}</th><td>{r.crop_ha:,.1f}</td>'
            f'<td>${r.public_usd:,.2f}</td><td><b>{r.mean:,.2f}</b></td>'
            f'<td>{r.p05:,.2f}</td><td>{r.p50:,.2f}</td><td>{r.p95:,.2f}</td></tr>'
            for r in table.sort_values("cps").itertuples())
        row = table.iloc[0]
        groups.append(f"""<section data-choice="{case}/{pol}/{rule}/{limit}">
<h3>{POLLUTANTS[pol]} · {LIMITS[limit]} · {RULES[rule]} · {CASES[case]}</h3>
<p>{int(row.inventories):,} inventories × {int(row.landscapes):,} maps × {int(row.responses):,} response settings × {int(row.replicates):,}
replicates = {int(row.n):,} evaluations per practice</p>
<div class="scroll"><table><thead><tr><th>Practice · CPS</th><th>Mean ha</th><th>Mean payment</th>
<th>Mean kg/yr</th><th>5th</th><th>Median</th><th>95th</th></tr></thead><tbody>{body}</tbody></table></div>
</section>""")
    return f'<div id="filters" hidden>{controls}</div><div aria-live="polite">{"".join(groups)}</div>'


def _exposure_inputs(folder, summary):
    """Require one matched sensitivity comparison per expected map and plan.

    Parameters
    ----------
    folder : pathlib.Path
        Completed Fivemile pilot.
    summary : pandas.DataFrame
        Validated summary with inventory and landscape counts.

    Returns
    -------
    tuple
        Paired nutrient management results and the separate waterway contact records.
    """
    dtype = {"landscape_seed": str}
    tp = pd.read_csv(folder / "susceptibility.csv", dtype=dtype)
    contact = pd.read_csv(folder / "contact" / "contact.csv", dtype=dtype)
    sample = summary[summary.case == "loads"].iloc[0]
    expected = set(product(range(1, int(sample.landscapes) + 1), range(1, int(sample.inventories) + 1)))
    if (len(tp) != len(expected) or set(zip(tp.landscape_id, tp.inventory)) != expected
            or tp.groupby("landscape_id").landscape_seed.nunique().ne(1).any()
            or tp.landscape_seed.nunique() != sample.landscapes):
        raise ValueError("Incomplete Fivemile susceptibility comparison")
    expected = set(product(CONTACT_LABELS, tp.landscape_seed.unique()))
    if len(contact) != len(expected) or set(zip(contact.case, contact.landscape_seed)) != expected:
        raise ValueError("Incomplete Fivemile waterway contact comparison")
    return tp, contact


def write_report(folder: Path, summary: pd.DataFrame, models: pd.DataFrame, design=Design()):
    """Write the standalone HTML review and vector figures from completed studies.

    Parameters
    ----------
    folder : pathlib.Path
        Staging directory containing the completed pilot and its exposure tables.
    summary : pandas.DataFrame
        Annual study summaries by science, pollutant and physical alternative.
    models : pandas.DataFrame
        Separate deterministic comparison on ten whole East Fork hosts.
    design : Design
        Fivemile payment schedule and independent program limits.
    """
    _check(summary, models)
    tp, contact = _exposure_inputs(folder / "pilot", summary)
    images = _figures(folder / "figures", summary, models, tp, contact)
    mass = tp.design_kg_yr.sum()
    fraction = f"{tp.exposed_kg_yr.sum() / mass:.1%}" if mass > 0 else "undefined (zero design mass)"
    mixture = contact[contact.case == "mixture"]
    means = contact.groupby("case").mean(numeric_only=True)
    balance = "".join(
        f"<tr><th>{CONTACT_LABELS[r.Index]}</th><td>{r.design_kg_yr:,.1f}</td><td>{r.exposed_kg_yr:,.1f}</td>"
        f"<td>{r.bypassed_kg_yr:,.1f}</td><td>{r.removed_kg_yr:,.1f}</td><td>{r.residual_kg_yr:,.1f}</td></tr>"
        for r in means.loc[list(CONTACT_LABELS)].itertuples())
    html = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Fivemile Creek · East Fork practice comparison</title>
<style>
*{{box-sizing:border-box}}body{{margin:0;background:#eff4f2;color:{INK};font:17px/1.56 system-ui,sans-serif}}
main{{max-width:1120px;margin:auto;background:white;border-top:8px solid {TEAL};padding:clamp(16px,5vw,60px)}}
h1,h2,h3{{line-height:1.16;letter-spacing:-.02em;text-wrap:balance}}
h1{{font-size:clamp(31px,5vw,50px);max-width:26ch;margin:14px 0}}h2{{margin:40px 0 14px}}
p{{max-width:86ch}}a,summary{{color:#00675f;text-underline-offset:3px}}summary{{cursor:pointer;font-weight:700}}
nav{{display:flex;flex-wrap:wrap;gap:8px 22px}}nav,.tag,label{{font-weight:650;font-size:15px}}
.tag{{letter-spacing:.10em;color:{TEAL}}}aside{{margin:28px 0 20px;background:#eef6f5;padding:clamp(14px,3vw,28px)}}
aside h2{{margin:0 0 18px}}aside p,li,figcaption{{font-size:15px;color:#385665}}
#filters:not([hidden]){{display:grid;grid-template-columns:repeat(4,1fr);gap:12px}}label{{min-width:0}}
select{{width:100%;padding:9px 4px;margin:5px 0;background:white;color:{INK};border:1px solid #90b1ae;font:15px system-ui}}
.scroll{{overflow-x:auto}}table{{width:100%;border-collapse:collapse;font:15px/1.5 system-ui;font-variant-numeric:tabular-nums}}
th,td{{white-space:nowrap;text-align:right;padding:9px;border-bottom:1px solid #c8dad9}}th:first-child{{text-align:left}}
thead{{background:{INK};color:white}}img{{width:100%;display:block;border:1px solid #d9e6e5}}figure{{margin:22px 0}}
figcaption,li{{margin:10px 0}}.note{{padding:15px 19px;border-left:4px solid {RUST};background:#fcf6ee}}
@media(max-width:860px){{#filters:not([hidden]){{grid-template-columns:repeat(2,1fr)}}body{{font-size:16px}}}}
@media(max-width:490px){{#filters:not([hidden]){{grid-template-columns:1fr}}}}
@media print{{main{{padding:0}}nav,#filters:not([hidden]){{display:none}}figure,section{{break-inside:avoid}}}}
</style></head><body><main>
<div class="tag">EAST FORK LITTLE MIAMI RIVER &nbsp; / &nbsp; OHIO</div>
<h1>What can a conservation program achieve in Fivemile Creek?</h1>
<p>Compare no-till, cover crops and nutrient management on the same land, then let the public budget
determine how much land each practice reaches. Each row describes a separate program.</p>
<nav><a href="#compare">Compare outcomes</a><a href="#decisions">Practice choice</a><a href="#science">Annual inputs</a><a href="#exposure">Exposure</a>
<a href="#sensitivity">Pathways and spatial patterns</a><a href="#wetland">Wetland bypass</a><a href="#land">Enrollment</a>
<a href="#models">Whole hosts</a><a href="#sources">Evidence</a><a href="figures/east_fork.pdf">Figures PDF</a></nav>
<aside id="compare"><h2>Annual reduction at the crop source</h2>
{_explorer(summary)}
<p>Reductions equal baseline minus scenario export. The percentiles describe simulated annual reductions in kg/yr.
Negative values indicate an increase. Payments cover one implementation. Totals across practices would count land twice.</p></aside>
<p class="note">These are modeled long-term outcomes on screened cropland. Delivery is set to one.
The results do not establish local performance, a change at a monitoring station or a whole-watershed percentage.</p>
<h2 id="science">What changes when the scientific inputs vary?</h2>
<p>The packaged statistical model first uses uniform rates, nominal effects and no placement failures.
Only enrollment varies within a strategy. The three reference studies split nitrogen and phosphorus into 30% surface,
40% shallow and 30% deep flow. All suspended solids use the surface pathway.</p>
<figure><img alt="Fixed annual reductions by practice, pollutant and constraint" src="{images['fixed']}"></figure>
<p>Next, each field and pollutant gets an independent draw. Every plan sees the same fields on a given map.
Rates average 25 kg TN, 1.3 kg TP and 250 kg TSS per hectare per year in expectation. Actual totals can
differ between maps. The program selects land before seeing these loads.</p>
<figure><img alt="Hypothetical field rankings by nitrogen rate and total mass" src="{images['fields']}"></figure>
<p>Compare the next figure with the uniform study to isolate field loading. See the
<a href="pilot/background_pathways.csv.gz">field rates and masses</a> for every map.
The <a href="pilot/enrolled_loads.csv">starting mass on enrolled land</a> is the sum over the units
selected for each plan, before accounting for susceptibility or treatment.</p>
<figure><img alt="Annual reductions with only field loading changed" src="{images['loads']}"></figure>
<p>Finally, the same maps are crossed with shared response and failure settings. Response draws
use symmetric uniform ranges around nominal effects and apply across installations of the same practice.
The model draws a failure probability between 5% and 25% and simulates failure by placement.
A failed placement retains 25% of its signed effect.</p>
<figure><img alt="Stochastic annual reductions by practice, pollutant and constraint" src="{images['stochastic']}">
<figcaption>The intervals describe the spread of simulated outcomes. They do not measure confidence in the mean.
Shared inputs and repeated inventories reduce the number of independent observations.
Treat rankings and tail estimates from small runs as provisional.</figcaption></figure>
<p>The <a href="pilot/variance.csv">variance components</a> describe differences among inventories,
among shared parameter sets, their interaction and variation among replicates within each combination.
These shares describe the simulated grid. They are undefined when the total variance is zero.</p>
<p>For multiple maps, the <a href="pilot/crossed_variance.csv">detailed variance table</a> separates
field maps, plans, response settings and their interactions. On a fixed map the same field keeps its
rate across all replicates. Individual placement failures can still vary.</p>
<h2 id="exposure">How much of the load can a BMP affect?</h2>
<p class="note">These two separate tests use hypothetical fractions and conditional removal rates.
They leave the program comparisons unchanged. Neither estimates the local probability of bypass.</p>
<h3>Phosphorus susceptible to a fertilizer timing change</h3>
<p>Recent and legacy phosphorus can respond differently (S21). On the same nutrient management plans
with uniform offers, compare the nominal effect with 25% removal of susceptible shallow phosphorus.
Test a fixed half, then a 20% chance of zero susceptibility and otherwise a beta fraction averaging 62.5%.
Both average 50% by design. The <a href="pilot/susceptibility.csv">realized mass-weighted share</a>
in the variable case was <b>{fraction}</b>. Other pathways retain their nominal effects.</p>
<h3>Sediment that misses a grassed waterway</h3>
<p>Runoff can follow the edges of a waterway
(<a href="https://www.nrcs.usda.gov/sites/default/files/2022-09/Grassed_Waterway_412_CPS_9_2020.pdf#page=3">NRCS 412, p. 3</a>).
One illustrative installation covers one quarter of a unit's sediment supply. It removes 40% of contacting
mass. Mean annual sediment masses below are in kg. The residual includes bypassed sediment and
{contact.outside_design_kg_yr.mean():,.1f} kg/yr outside the design.</p>
<div class="scroll"><table><thead><tr><th>Contact</th><th>In design</th><th>Contacting</th>
<th>Bypassed</th><th>Removed</th><th>Residual</th></tr></thead><tbody>{balance}</tbody></table></div>
<p>Compare <a href="pilot/contact/contact.csv">contact by map</a> at a fixed half, a beta fraction
averaging half, and the same zero-or-partial distribution used above. Both beta distributions use
concentration 12. With an assumed 20% chance of complete bypass, <b>{mixture.fraction.eq(0).sum()}
of {len(mixture)} maps</b> drew zero contact in the mixture. The separate no-contact case always
demonstrates complete bypass.</p>
<figure><img alt="Paired phosphorus sensitivity and separate sediment contact tests" src="{images['exposure']}"></figure>
<h2 id="sensitivity">Can a different pathway reverse the ranking?</h2>
<p>On identical land with nominal effectiveness, cover crops remove five percentage points more nitrogen
than nutrient management on the surface and shallow pathways. Nutrient management removes ten points more
on the deep pathway. Their modeled benefits are equal when one third of enrolled nitrogen travels deep.
The threshold applies to <a href="pilot/tn_threshold.csv">these matched plans</a> with failures disabled.
The figure counts all three offer rules. Repeated maps and related plans make these comparisons dependent.</p>
<p>Compare the wide pathway split on uniform rates with the fixed reference. Compare the narrow and wide
splits on variable rates with persistent field loads. For each field, total nitrogen and phosphorus stay
constant as the shares vary. The two conditional beta draws use concentrations of 80 or 8, respectively.
Both retain 30%, 40% and 30% as expected pathway fractions. Suspended solids stay on the surface.</p>
<figure><img alt="Paired nitrogen reductions versus the deep fraction of enrolled mass" src="{images['pathways']}"></figure>
<h3>How does spatial dependence affect targeting and treatment?</h3>
<p>On the left, compare independent field rates with partial sharing in
<a href="pilot/inputs/neighborhoods.csv">1 km grid cells</a> and a common regional draw per pollutant.
Each field uses its cell rate with probability 0.7. The other fields retain independent draws.
All three cases fix pathway shares. Changing the grouping can change the total mass on a simulated map.</p>
<p>On the right, <a href="pilot/load_contact/load_contact_routes.csv">the same local waterways</a>
receive different assignments of the same contact fractions. Average contact across sites stays at 50%.
The share of sediment reaching treatment depends on which sites have the highest loads.
The extreme orderings bound removal for these fractions and the assumed 40% conditional effect.</p>
<figure><img alt="Changes in targeting benefits and sediment removal under separate dependence assumptions" src="{images['dependence']}"></figure>
<p>Inspect the <a href="pilot/sensitivity_pathways.csv.gz">field mass balances</a>,
<a href="pilot/sensitivity_enrolled.csv.gz">enrolled masses</a> and
<a href="pilot/load_contact/load_contact.csv">mass-weighted contact for each map</a>.
The <a href="pilot/paired.csv">paired table</a> counts strict ranking reversals against the named reference.
A tie in either comparison does not count. These assumptions have no estimated local probabilities.</p>
<h2 id="decisions">Which practice would you choose?</h2>
<p>The <a href="decisions/index.html">paired decision review</a> follows the same plans through
four sets of assumptions about field loads, pathways and treatment. Compare the leader by mean
annual reduction with the winner on each draw. The gap shows how much more the best practice
on that draw could have removed. Treat each set of assumptions separately.</p>
<p>Open the <a href="decisions/decisions.pdf">decision figures</a>,
<a href="decisions/scores.csv">practice scores</a>,
<a href="decisions/pairs.csv">paired differences</a> or
<a href="decisions/variance.csv">variance components</a>.</p>
<h2 id="wetland">Where does wetland bypass change export?</h2>
<p>Follow a <a href="wetland/index.html">seven-parcel network</a> from an upstream branch through a
hypothetical constructed wetland to a downstream reporting point. The six cases reuse the same design,
cost and source loads. The network uses whole parcels and illustrative delivery ratios. It is separate
from the crop practice comparison.</p>
<p>Open the <a href="wetland/wetland.pdf">wetland PDF</a>, inspect <a href="wetland/routes.csv">source and
pathway records</a> or compare <a href="wetland/outcomes.csv">paired exports</a> with the
<a href="wetland/benchmark/outcomes.csv">four-hectare benchmark</a>.</p>
<h2 id="land">How does enrollment shape the comparison?</h2>
<p>Matched plans enroll identical crop units within a {design.area_limit_acres:,}-acre cap.
Budget plans spend up to ${design.public_budget_usd:,.2f} using {escape(design.pricing_label)} (S01, S45–S46).
The <a href="pilot/design.json">recorded rates</a> apply independently of the acreage limit.
Enrollment stops before the next whole unit would exceed the limit.</p>
<p>The packaged generator selects whole fields. Offers give every unit an equal initial chance,
favor crop area, or equally weight crop and mapped drainage
area shares. The drainage screen influences selection only (S42). Separate prior-use scenarios exclude
simulated existing participants using county proxies for no-till and cover crops (S15).</p>
<figure><img alt="Mean hectares enrolled under the three offer rules and constraints" src="{images['area']}"></figure>
<h2 id="models">What changes on ten whole East Fork hosts?</h2>
<p>This separate deterministic check compares full parcels with suitable inputs for both formulations.
First remove subsurface treatment credit, then substitute PLET surface coefficients, then change the
source calculation. Interpreting the size of each step depends on this order.</p>
<figure><img alt="Whole-host reductions in kg per year by annual model step" src="{images['models']}"></figure>
<h2 id="sources">Evidence and reproducibility</h2>
<p>Open the <a href="pilot/summary.csv">strategy summaries</a>, <a href="pilot/paired.csv">paired comparisons</a>,
<a href="pilot/evaluations.csv">individual evaluations</a> or <a href="models.csv">whole-host results</a>.
Use the <a href="pilot/plans.csv.gz">booked plans</a> to check the ordered fields and payments.
The run manifest hash in each pilot evaluation identifies its verified annual model run.
The generated <a href="pilot/inputs/study_fixed.yaml">fixed</a>,
<a href="pilot/inputs/study_loads.yaml">field load</a> and
<a href="pilot/inputs/study_stochastic.yaml">stochastic</a> studies record the reference designs. Replay the separate
<a href="pilot/inputs/study_paths_uniform.yaml">uniform-rate</a>,
<a href="pilot/inputs/study_paths_narrow.yaml">narrow</a> and
<a href="pilot/inputs/study_paths_wide.yaml">wide</a> pathway cases, or the
<a href="pilot/inputs/study_neighborhood.yaml">neighborhood</a> and
<a href="pilot/inputs/study_regional.yaml">regional</a> loading cases.</p>
<details><summary>Selected sources and locations</summary><ul>{''.join(_sources())}</ul></details>
<p><a href="evidence/source_guide.csv">Full source guide</a> · Field starting loads, effectiveness, adoption and
failure assumptions need local validation. External references require internet access.</p>
</main>
<script>
const filters = document.querySelector('#filters');
function refresh() {{
  const choice = Array.from(filters.querySelectorAll('select'), field => field.value).join('/');
  document.querySelectorAll('[data-choice]').forEach(group => group.hidden = group.dataset.choice !== choice);
}}
filters.addEventListener('change', refresh);
filters.hidden = false;
refresh();
</script></body></html>
"""
    (folder / "index.html").write_text(html, encoding="utf-8")
