"""Vector summary of phosphorus performance, budget use and paired uncertainty."""

from math import isfinite

from matplotlib import rc_context
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.figure import Figure

from scripts.east_fork_pilot_plans import RULES
from scripts.east_fork_practice_costs import DEFAULT_SCHEDULE
from scripts.east_fork_wetland_report import INK, MUTED, PALE, RUST, TEAL


def _page(number, title, subtitle, notes):
    """Prepare a landscape report page in points.

    Parameters
    ----------
    number : int
        Page number.
    title, subtitle : str
        Main question and comparison scope.
    notes : tuple
        Interpretation and cautions below the figure.

    Returns
    -------
    matplotlib.axes.Axes
        Drawing area with an upper-left origin.
    """
    page = Figure(figsize=(864 / 72, 536 / 72), facecolor="white")
    ax = page.add_axes([0, 0, 1, 1], xlim=(0, 864), ylim=(536, 0))
    ax.set_axis_off()
    ax.text(34, 32, "EAST FORK    /    FIVEMILE CREEK                                     FIELD PRACTICES     •     FY 2025",
            color=TEAL, weight="bold", size=10)
    ax.text(830, 32, f"PUBLIC FUNDING     /     0{number}", ha="right", size=10, color=MUTED)
    ax.text(33, 72, title, size=21, weight="bold", color=INK)
    ax.text(34, 98, subtitle, size=11, color=MUTED)
    ax.hlines([114, 427], 34, 830, color=PALE, lw=1.3)
    for i, note in enumerate(notes):
        ax.text(34, 453 + 22 * i, note, color=INK if not i else MUTED, weight="bold" if not i else "normal")
    return ax


def _value(x, spec=",.2f"):
    """Format a finite amount or show a missing estimate.

    Parameters
    ----------
    x : float
        Amount or missing value.
    spec : str
        Numeric display precision.

    Returns
    -------
    str
        Display value with a typographic minus.
    """
    return format(x, spec).replace("-", "−") if isfinite(x) else "—"


def _perspectives(programs, cap, validation):
    """Show costs per kg for county practices and the two alternate 590 payments.

    Parameters
    ----------
    programs : pandas.DataFrame
        Primary TP budget results ordered by payment and offer rule.
    cap, validation : str
        Formatted public cap and external evidence status.

    Returns
    -------
    matplotlib.figure.Figure
        Paired public and resource costs for each alternative.
    """
    ax = _page(1, "What does a kilogram of phosphorus reduction cost?",
               f"Uniform offers   /   {cap} per program   /   Partial shallow phosphorus response at the crop source",
               ("Each point divides mean dollars spent by mean annual kilograms avoided. Lower values cost less per kg.",
                "Public payments determine enrollment. Gross costs value the resources used. Adding the two would count transfers twice.",
                "A dash marks a zero or adverse mean reduction. Page 3 compares paired estimates and their simulation errors.",
                validation))
    rows = programs.loc[(programs.rule == "uniform") & ((programs.price_case == DEFAULT_SCHEDULE)
                                                        | (programs.cps == 590))]
    hi = rows[["public_usd_kg", "gross_usd_kg"]].max().max()
    scale = 269 / hi if isfinite(hi) and hi > 0 else 0.
    for x, title in [(34, "Practice"), (268, "Paid / ac"), (374, "TP kg/yr"), (740, "Public"), (830, "Gross")]:
        ax.text(x, 145, title, ha="left" if x == 34 else "right", weight="bold",
                color={740: TEAL, 830: RUST}.get(x, INK))
    ax.text(410, 145, "Cost per kg avoided  ·  USD", weight="bold", color=INK)
    names = {329: "329   No-till", 340: "340   Cover crop", 590: "590   Nutrient management"}
    for i, r in enumerate(rows.itertuples()):
        y = 181 + 51 * i
        ax.hlines(y - 23, 34, 830, color=PALE)
        ax.text(34, y + 4, names[r.cps], weight="bold", color=INK, size=10)
        ax.text(268, y + 4, f"${r.payment_usd_ac:.2f}", ha="right", color=MUTED)
        ax.text(374, y + 4, _value(r.mean_avoided_kg_yr), ha="right", color=INK)
        for offset, amount, end, color, shape in ((-5, r.public_usd_kg, 740, TEAL, "o"),
                                                (5, r.gross_usd_kg, 830, RUST, "D")):
            if isfinite(amount):
                x = 400 + scale * amount
                ax.hlines(y + offset, 400, x, lw=1.8, color=color)
                ax.plot(x, y + offset, shape, color=color, ms=5)
            ax.text(end, y + 4, _value(amount), color=color, ha="right", weight="bold")
    return ax.figure


def _funding(nutrient, cap):
    """Distinguish re-enrollment from repricing unchanged acres.

    Parameters
    ----------
    nutrient : pandas.DataFrame
        Budget-limited nutrient management accounts for each rule and payment.
    cap : str
        Funding cap.

    Returns
    -------
    matplotlib.figure.Figure
        Reconciled funding and gross benchmark accounts.
    """
    ax = _page(2, "How much land fits under the public spending cap?",
               f"Nutrient management (590)   /   {cap} per program   /   Average acres and whole dollars after re-enrollment",
               ("Fixed overrun is the extra funding needed to keep the original county fields. All other columns use re-enrollment.",
                "Each rule stops at the first eligible whole field it cannot fund. Unused dollars stay with that program.",
                "Residual equals gross benchmark less public payment. A negative amount does not establish farm savings.",
                "All payments retain the synthetic-only treatment. Net farm cost needs operating, savings and revenue records."))
    positions = [86, 176, 271, 385, 472, 577, 681, 830]
    labels = ["590 / ac", "Offer rule", "Acres", "Payment", "Unused", "Gross", "Residual", "Fixed overrun"]
    for x, title in zip(positions, labels, strict=True):
        ax.text(x, 144, title, ha="right", color=INK, weight="bold")
    for i, r in enumerate(nutrient.itertuples()):
        y = 174 + 26 * i + 10 * (i // 3)
        if i % 3 == 0:
            ax.hlines(y - 18, 34, 830, color=PALE)
        amounts = (r.mean_acres, r.mean_public_usd, r.mean_unspent_usd, r.mean_gross_usd, r.mean_residual_usd,
                   r.mean_fixed_overrun_usd)
        values = [f"${r.payment_590_usd_ac:.2f}", r.rule.title(), *[_value(a, ",.0f") for a in amounts]]
        for x, value in zip(positions, values, strict=True):
            ax.text(x, y, value, color={385: TEAL, 577: RUST}.get(x, INK), ha="right")
    return ax.figure


def _differences(gaps):
    """Plot the paired mass gap and the two cost ratio differences.

    Parameters
    ----------
    gaps : pandas.DataFrame
        Nine primary TP comparisons ordered by price then rule.

    Returns
    -------
    matplotlib.figure.Figure
        Signed point estimates with two-MCSE segments.
    """
    n = int(gaps.blocks.iloc[0])
    note = (f"Segments extend two Monte Carlo standard errors on either side of the mean across {n} independent blocks."
            if n > 1 else "A single block cannot estimate Monte Carlo error. The dots show point estimates only.")
    count = gaps.direction.eq("unresolved").sum()
    title = f"The phosphorus ranking is unresolved in {count} of {len(gaps)} comparisons"
    ax = _page(3, title,
               "Nutrient management (590) minus no-till (329)   /   Budget programs   /   Partial shallow phosphorus response",
               (note, "A positive mass gap favors 590. A negative cost gap means 590 costs less per kg. Each plot has its own scale.",
                "Cost differences use paired first-order errors. Near-zero mean reductions make cost ratios unreliable.",
                "These errors describe simulation precision. They exclude uncertainty about the prices and model assumptions."))
    ax.text(34, 143, "590 / ac", color=INK, weight="bold")
    ax.text(104, 143, "Offer rule", color=INK, weight="bold")
    panels = [(261, "TP avoided (kg/yr)", "mean_kg_yr", "mcse_kg_yr", INK),
              (479, "Public (USD/kg)", "public_gap_usd_kg", "public_gap_mcse_usd_kg", TEAL),
              (697, "Gross (USD/kg)", "gross_gap_usd_kg", "gross_gap_mcse_usd_kg", RUST)]
    for center, title, key, error, color in panels:
        ax.text(center + 21, 143, title, color=color, weight="bold", ha="center")
        extent = (gaps[key].abs() + 2 * gaps[error].fillna(0)).max()
        scale = 69 / extent if isfinite(extent) and extent > 0 else 0.
        ax.vlines(center, 166, 409, color="#aec2c4", lw=1)
        for x, value in [(-69, -extent), (0, 0), (69, extent)]:
            ax.text(center + x, 160, _value(value, ".3g"), color=MUTED, size=8, ha="center")
        for i, (_, row) in enumerate(gaps.iterrows()):
            y = 182 + 25 * i + 9 * (i // 3)
            if key == "mean_kg_yr":
                if i % 3 == 0:
                    ax.hlines(y - 14, 34, 830, color=PALE)
                ax.text(34, y + 3, f"${row.payment_590_usd_ac:.2f}", color=INK)
                ax.text(104, y + 3, row.rule.title(), color=INK)
            value, se = row[key], row[error]
            if isfinite(value):
                x = center + scale * value
                if isfinite(se):
                    ax.hlines(y, x - 2 * scale * se, x + 2 * scale * se, lw=1.8, color=color)
                ax.plot(x, y, "o", ms=5, color=color)
            ax.text(center + 128, y + 3, _value(value, "+.3g"), ha="right", color=color, size=9.5)
    return ax.figure


def write_figures(path, table, gaps, design, n_holdouts, *, native=False):
    """Write a reproducible three-page vector review of the primary phosphorus comparison.

    Parameters
    ----------
    path : pathlib.Path
        Output PDF.
    table, gaps : pandas.DataFrame
        Program estimates and paired contrasts.
    design : dict
        Saved public and area constraints.
    n_holdouts : int
        Count of separately scored external records.
    native : bool, optional
        Label the fresh framework experiment and its independent block count.
    """
    cap = f"${design['public_budget_usd']:,.2f}"
    evidence = (f"For {n_holdouts} external records, see validation.csv for errors by evidence type and scope."
                if n_holdouts else "Local validation remains pending. No held-out cost records were supplied.")
    scope = "case == 'susceptible' and pollutant == 'TP' and limit == 'budget'"
    programs = table.query(scope).copy()
    programs["order"] = programs.rule.map(dict(zip(RULES, range(len(RULES)))))
    programs = programs.sort_values(["payment_590_usd_ac", "order", "cps"])
    pairs = gaps.query(scope + " and left_cps == 590 and right_cps == 329").set_index(["price_case", "rule"])
    nutrient = programs[programs.cps == 590]
    pairs = pairs.loc[list(zip(nutrient.price_case, nutrient.rule))].reset_index()
    # The single-block analysis supplies None for every mass MCSE.
    pairs["mcse_kg_yr"] = pairs.mcse_kg_yr.astype(float)
    with rc_context({"font.size": 10.5, "pdf.fonttype": 42}), PdfPages(
            path, metadata={"Title": "Fivemile Creek | Program costs", "CreationDate": None}) as pdf:
        for page in (_perspectives(programs, cap, evidence), _funding(nutrient, cap), _differences(pairs)):
            if native:
                label = f"NEW STUDIES   /   {int(pairs.blocks.iloc[0])} BLOCKS"
                page.axes[0].text(612, 32, label, ha="center", size=9, color=TEAL, weight="bold")
            pdf.savefig(page)
