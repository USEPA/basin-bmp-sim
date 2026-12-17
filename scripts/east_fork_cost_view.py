"""Offline explorer for the paired Fivemile program costs and reductions."""

import json


def render(table, gaps, design, n_holdouts, *, native=False):
    """Embed the program and contrast results in a portable, filterable report.

    Parameters
    ----------
    table, gaps : pandas.DataFrame
        Per-program cost effectiveness and paired practice comparisons.
    design : dict
        Public budget and matched acreage limit from the original review.
    n_holdouts : int
        Count of external validation records, excluding all simulated outcomes.
    native : bool, optional
        Link the two native ledgers and distinguish fresh studies from historical reports.

    Returns
    -------
    str
        Complete HTML with data embedded locally and links to companion files.
    """
    labels = ["price_case", "rule", "limit", "case", "pollutant"]
    metrics = ["cps", "payment_590_usd_ac", "blocks", "draws", "mean_acres", "mean_public_usd",
               "mean_gross_usd", "mean_residual_usd", "mean_unspent_usd", "mean_avoided_kg_yr",
               "mcse_kg_yr", "forgone_kg_yr", "nonpositive_share", "public_usd_kg", "gross_usd_kg",
               "public_mcse_usd_kg", "gross_mcse_usd_kg", "ratio_status", "leads_all_pairs"]
    if native:
        metrics += ["target_kg_yr", "target_fraction", "affordable_fraction", "joint_fraction"]
    paired = ["left_cps", "right_cps", "mean_kg_yr", "mcse_kg_yr", "direction",
              "public_gap_usd_kg", "gross_gap_usd_kg", "public_gap_mcse_usd_kg", "gross_gap_mcse_usd_kg"]
    payload = [table[labels + metrics].to_json(orient="records", double_precision=15),
               gaps[labels + paired].to_json(orient="records", double_precision=15),
               json.dumps([design["public_budget_usd"], design["area_limit_acres"], n_holdouts], allow_nan=False)]
    scope = " &nbsp; / &nbsp; FRAMEWORK STUDIES" if native else ""
    links = ('<a href="fixed_treatment.csv">Fixed treatments</a> <a href="reenrollment.csv">New enrollment</a> '
             '<a href="primary_tp.csv">Primary TP comparisons</a>' if native
             else '<a href="plan_accounts.csv">Plan accounts</a>')
    page = _PAGE.replace("<!--scope-->", scope).replace("<!--accounts-->", links)
    page = page.replace("<!--targets-->", _TARGETS if native else "")
    return page.replace("/*DATA*/", ",\n".join(payload).replace("<", r"\u003c"))


_TARGETS = """<section><h2>Target and affordability</h2>
<div class="scroll" tabindex="0"><table><thead><tr><th>Practice</th><th>Target kg/yr</th>
<th>Met target</th><th>Within budget</th><th>Met both</th></tr></thead><tbody id="targets"></tbody></table></div>
<p>Shares come from the framework reports for the selected program. Matched land has no dollar cap.
These example targets have no regulatory interpretation. Two independent blocks give only one degree
of freedom for estimating Monte Carlo error.</p></section>"""


_PAGE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Cost per kilogram avoided | Fivemile Creek</title>
<style>
*{box-sizing:border-box}body{margin:0;color:#163747;background:#f2f6f6;font:16px/1.48 system-ui,sans-serif}
main{max-width:1160px;margin:auto;padding:24px}a{color:#05655e;text-underline-offset:3px}
header,nav{display:flex;gap:12px 22px;align-items:center;flex-wrap:wrap;font-size:14px}
header{justify-content:space-between;font-weight:bold;color:#05655e;letter-spacing:.04em}
h1{font-size:clamp(27px,4vw,40px);letter-spacing:-.035em;line-height:1.12;margin:22px 0 10px}
h2{font-size:20px;margin:0 0 8px}p{color:#435f69;margin:6px 0 12px;font-size:15px}
form,#costs{display:grid;gap:14px;grid-template-columns:repeat(auto-fit,minmax(min(100%,188px),1fr))}
form{margin-top:22px}label{min-width:0;font-size:13px;font-weight:650}
select{min-width:0;display:block;width:100%;margin-top:4px;padding:10px 4px;border:1px solid #8fa8ae;border-radius:5px;background:white;color:inherit;font:15px system-ui}
#status{border-left:4px solid #007669;padding:10px 14px;margin:20px 0;background:#dfefeb;color:#123f3b}
#costs{grid-template-columns:repeat(auto-fit,minmax(min(100%,270px),1fr))}
section,article{background:white;border:1px solid #d8e3e3;border-radius:8px;padding:18px;font-variant-numeric:tabular-nums}
section{margin:16px 0}article h2{font-size:18px}article p{font-size:14px;margin-bottom:0}
.cost{display:flex;justify-content:space-between;gap:8px;align-items:baseline;margin-top:14px;font-size:14px}
.cost strong{font-size:20px}small{display:block;color:#465f69}i{display:block;height:6px;background:#1766a0;margin:5px 0}
.gross{background:#08796b}.scroll{overflow:auto}table{width:100%;border-collapse:collapse;font-size:14px}
th,td{padding:9px 8px;text-align:right;border-bottom:1px solid #e3ebee;white-space:nowrap}
th{background:#eef4f4}tr>*:first-child{text-align:left}tbody th{background:white}
@media(max-width:600px){main{padding:14px}section{padding:12px}form{grid-template-columns:repeat(2,minmax(0,1fr))}}
@media print{main{padding:0}header a,nav{display:none}article,section{break-inside:avoid}.scroll{overflow:visible}}
</style></head><body><main>
<header><span>EAST FORK &nbsp; / &nbsp; FIVEMILE CREEK<!--scope--></span><a href="report.pdf">Open the PDF report</a></header>
<h1>Cost per kilogram avoided</h1>
<p>Compare one crop year at the modeled crop source. Each practice has its own spending or acreage limit.</p>
<noscript>Open the PDF or CSV files below to review results without JavaScript.</noscript>
<form id="filters">
<label>Pollutant<select name="pollutant"><option value="TP">Phosphorus (TP)</option><option value="TN">Nitrogen (TN)</option><option value="TSS">Suspended solids</option></select></label>
<label>Scientific case<select name="case"><option value="susceptible">Partial TP response</option><option value="clustered">Local sharing</option><option value="combined">Variable pathways</option><option value="stochastic">Reference</option></select></label>
<label>Offer order<select name="rule"><option value="uniform">Uniform</option><option value="area">Crop area</option><option value="drainage">Drainage</option></select></label>
<label>Constraint<select name="limit"><option value="budget">Budget</option><option value="matched">Same land</option><option value="prior">Exclude prior users</option></select></label>
<label>590 payment per acre<select name="price_case" id="price"></select></label>
</form>
<p id="status" role="status"></p>
<div id="costs"></div>
<p>Each bar divides mean FY 2025 dollars by mean kilograms avoided. The bars share a scale within this selection.
Monte Carlo standard errors (MCSE) describe simulation precision. A dash indicates an unavailable estimate.</p>
<section><h2>Annual reductions at the crop source</h2>
<div class="scroll" tabindex="0"><table><thead><tr><th>Practice</th><th>Avoided kg/yr</th><th>MCSE kg/yr</th>
<th>Forgone kg/yr</th><th>Zero or adverse</th></tr></thead><tbody id="effects"></tbody></table></div>
<p>Forgone reduction measures the shortfall from the highest sample mean. The last column gives the share of draws with negligible or adverse effects.</p>
<h2>Paired differences</h2><div class="scroll" tabindex="0"><table><thead><tr><th>Left − right</th><th>Gap kg/yr</th>
<th>MCSE kg/yr</th><th>Mass favors</th><th>Public $/kg</th><th>Public MCSE</th><th>Gross $/kg</th><th>Gross MCSE</th></tr></thead><tbody id="pairs"></tbody></table></div>
<p>Positive mass gaps favor the left practice. Negative cost gaps mean it costs less per kg.
A mass lead requires a gap larger than two MCSEs with the same sign after omitting each block in turn.
This check applies to avoided mass only. It cannot establish a lowest cost per kilogram.</p></section>
<!--targets-->
<section><h2>Mean enrollment and spending</h2><div class="scroll" tabindex="0"><table><thead><tr><th>Practice</th><th>Acres</th>
<th>Public</th><th>Gross</th><th>Residual</th><th>Unspent</th></tr></thead><tbody id="accounts"></tbody></table></div>
<p>Public payments determine enrollment under a budget. Matched land uses an acreage cap.
The residual equals the gross resource benchmark less the public payment. Net farm costs remain unknown.
A negative residual means the payment exceeds the benchmark.
Only the 590 payment varies across schedules. The synthetic fertilizer design stays the same.</p>
<p id="validation"></p></section>
<nav aria-label="Download data"><a href="cost_effectiveness.csv">All programs</a><a href="practice_gaps.csv">Paired gaps</a>
<!--accounts--><a href="schedules.json">Rates</a>
<a href="validation.csv">Validation</a><a href="holdout_template.csv">Holdout template</a></nav>
</main><script>
"use strict";
const [table,gaps,[budget,area,n]] = [/*DATA*/];
const el = id => document.getElementById(id), names = {329:"No-till",340:"Cover crops",590:"Nutrient management"};
const fmt = x => x === null ? "—" : Math.abs(x) < .01 && x !== 0 ? x.toPrecision(2) :
    x.toLocaleString("en-US",{minimumFractionDigits:2,maximumFractionDigits:2});
const usd = x => x === null ? "—" : (x < 0 ? "−$" : "$") + fmt(Math.abs(x));
const prices = new Map(table.map(r => [r.price_case,r.payment_590_usd_ac]));
for (const [key,value] of [...prices].sort((a,b) => a[1]-b[1]))
    el("price").add(new Option(usd(value) + (key === "county_standard" ? " · County" : ""),key));
el("price").value = "county_standard";
el("validation").textContent = n ? n + " external records scored. See validation results by evidence type." :
    "Local validation is pending. No held-out cost records were supplied.";
function add(parent,tag,text) {
    const node = document.createElement(tag);
    node.textContent = text;
    return parent.appendChild(node);
}
function row(id,values) {
    const tr = el(id).insertRow();
    values.forEach((value,i) => add(tr,i ? "td" : "th",value));
}
function update() {
    const filters = [...new FormData(el("filters"))];
    const matches = r => filters.every(([key,val]) => r[key] === val);
    const rows = table.filter(matches).sort((a,b) => a.cps-b.cps), first = rows[0];
    const scale = Math.max(...rows.flatMap(r => [r.public_usd_kg,r.gross_usd_kg]));
    const leader = rows.find(r => r.leads_all_pairs);
    const cap = first.limit === "matched" ? fmt(area)+" acres" : usd(budget)+" per program";
    const note = first.limit === "prior" ? " Prior-use exclusions cover only 329 and 340." : "";
    el("status").textContent = cap+" · "+first.draws+" draws per practice · "+first.blocks+" independent block"+(first.blocks === 1 ? ". " : "s. ")+
        (leader ? names[leader.cps]+" leads all paired mass comparisons." : "The highest mean reduction remains uncertain.")+note;
    for (const id of ["effects","accounts","pairs","costs"]) el(id).replaceChildren();
    if (el("targets")) el("targets").replaceChildren();
    for (const r of rows) {
        const name = r.cps+" · "+names[r.cps], card = add(el("costs"),"article","");
        add(card,"h2",name);
        for (const key of ["public","gross"]) {
            const rate = r[key+"_usd_kg"], cost = add(card,"div",key === "public" ? "Public $/kg" : "Gross $/kg");
            cost.className = "cost";
            add(cost,"strong",usd(rate));
            const bar = add(card,"i","");
            bar.className = key;
            bar.style.width = (scale ? 100*rate/scale : 0)+"%";
            add(card,"small","MCSE "+(r[key+"_mcse_usd_kg"] === null ? "—" : usd(r[key+"_mcse_usd_kg"])+"/kg"));
        }
        const flags = {near_zero:"Near-zero reduction",adverse:"Adverse effect",one_block:"Single block. Precision unavailable.",
                       uncertain:"Imprecise reduction. Treat ratios with caution."};
        if (flags[r.ratio_status]) add(card,"p",flags[r.ratio_status]);
        if (el("targets")) {
            const share = x => x === null ? "—" : fmt(100*x)+"%";
            row("targets",[name,fmt(r.target_kg_yr),share(r.target_fraction),share(r.affordable_fraction),share(r.joint_fraction)]);
        }
        row("effects",[name,fmt(r.mean_avoided_kg_yr),fmt(r.mcse_kg_yr),fmt(r.forgone_kg_yr),fmt(100*r.nonpositive_share)+"%"]);
        row("accounts",[name,fmt(r.mean_acres),usd(r.mean_public_usd),usd(r.mean_gross_usd),usd(r.mean_residual_usd),usd(r.mean_unspent_usd)]);
    }
    for (const p of gaps.filter(matches))
        row("pairs",[p.left_cps+" − "+p.right_cps,fmt(p.mean_kg_yr),fmt(p.mcse_kg_yr),
            p.direction === "unresolved" ? "Unresolved" : names[p.direction === "positive" ? p.left_cps : p.right_cps],
            usd(p.public_gap_usd_kg),usd(p.public_gap_mcse_usd_kg),usd(p.gross_gap_usd_kg),usd(p.gross_gap_mcse_usd_kg)]);
}
el("filters").addEventListener("change",update);
update();
</script></body></html>"""
