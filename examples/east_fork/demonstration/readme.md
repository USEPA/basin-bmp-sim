# What changes the choice of practice in East Fork?

**Begin with a common public budget.** Under the reference response,
nutrient management reaches 2.64 times as much crop area as cover crops.
It has the largest expected nitrogen reduction under the cap. On identical
land, their expected nitrogen reductions are within 2% of each other.
The constraint is part of the scientific question.

This offline demonstration compares additional no-till (329), cover
crops (340) and nutrient management (590). It estimates long-term annual
changes in total nitrogen (TN), total phosphorus (TP) and total suspended
solids (TSS) at the crop source. Positive kg/yr means less export.
The [evidence review](evidence.md) links the 31 design decisions to
their basis, checks and remaining limitations. The four original
[example studies](../readme.md) retain their inputs.

## Reproduce the review

From the repository root, install the project once with
`python -m pip install -e .`. Use a new output directory for the run.

```bash
python -m scripts.east_fork_demo outputs/east_fork_demo
```

Open `outputs/east_fork_demo/index.html` in a browser. The report, figures
and tables are local. Only the external citations need internet access.
Allow a few minutes and about 625 MiB of temporary grid space. The annual
controls can report parcels crossing HUC boundaries. The separate
Fivemile experiment clips the actual crop fragments to its boundary.

Check the saved outputs against their manifest without rerunning either model.

```bash
python -m scripts.east_fork_demo outputs/east_fork_demo --verify
```

The [runner](../../../scripts/east_fork_demo.py) checks the
[55 original files](../evidence/baseline_files.csv) and
[supplementary inputs](inputs.csv), treating LF and CRLF as equivalent
in text inputs. It records input and result SHA-256 digests, script and
template fingerprints, package versions, seed and experiment dimensions.
Verification checks installed input digests and recorded result bytes.
It ignores additional user files. It cannot authenticate a replaced
manifest or establish scientific validity. Compare numerics across fresh
runs, since GeoPackage timestamps and graphics libraries can change bytes.

## Choose the comparison that answers the question

| Question | Reference | Reason to change it |
|---|---|---|
| What can a public program purchase? | Uniform order, common $87,990 cap, statistical response | Vary participation assumptions and check whether the apparent advantage depends on payment rates or available acreage. |
| What changes if the practice alone changes? | Same ordered crop units within each draw | Keep the same land and loads. Check independent and linked practice coefficients. |
| Is it useful to prioritize mapped drainage? | Compare drainage weighting with area weighting at the same cap | The benefit depends on whether the screen identifies responsive pathways. Prioritizing the same map used to calculate credit cannot validate the screen. |
| Do different model equations change the answer? | Whole-host comparison, fixed implementation and no failure | Separate the effects of pathway credit, coefficients and load generation. The model comparison uses different land from the program experiment. |

The reference is a transparent benchmark with the existing statistical
means and no assumed targeting preference. The land, eligibility,
coefficients and response dependence have yet to be established for
actual local farms. The uniform rule gives equal initial chances to
units of very different sizes. Check the other rules before interpreting
a ranking. The [pilot methods](../pilot/readme.md) document the other
cases, equations, implementation constraints and limits of each transfer.

### The primary funding comparison

The 309 Fivemile [candidate units](../pilot/land.md) contain 3,635.75
crop hectares, including 399.44 ha of mapped tile overlap. The cap uses
the modeled acreage in [Project 1a](../evidence/readme.md#d03--which-acreage-belongs-in-the-comparison)
and the [Ohio FY 2025 payment schedule](../practices/costs.md). Each
offer covers one entire retained crop unit. Unused funds arise when the
next unit would exceed the cap. Cost is for one implementation.

| Uniform offers, reference response | Mean public payment | Enrolled ha | TN kg/yr | TP kg/yr | TSS kg/yr |
|---|---:|---:|---:|---:|---:|
| No-till | $87,535 | 2,046 | 3,632 | 321 | 317,841 |
| Cover crops | $86,440 | 557 | 4,446 | 112 | 74,095 |
| Nutrient management | $87,436 | 1,471 | 11,589 | 450 | 16,322 |

These reductions average the scientific inputs analytically over the
576 sampled plans per option. All three offer rules crossed with the
five comparable scientific cases give the same TN and TSS leaders under
this cap. TP changes more. Under uniform offers and mapped shallow credit,
no-till leads with 349 kg TP/yr compared with 222 for nutrient management.
The extra adverse TP case applies only to cover crops. The prior-use
cases have no counterpart for nutrient management. Neither enters a
three-way ranking. These cases have no probability weights.

### Why implementation can appear to matter so little

In the pilot, the spatial loading pattern persists for one paired
long-term realization. The next inventory, parameter set or replicate
gets a fresh draw. A uniform expected load and similar enrolled areas
give plans similar expected benefits even if they reach different fields.
Holding a particular load map fixed across plans asks a different question.

With average effectiveness, plan standard deviation for matched cover
crop TN is 73 kg/yr on uniform loads. With one hypothetical heterogeneous
map shared by the plans, the square root of the expected plan variance
is 692 kg/yr. Both use the same enrolled fields. This suggests a use
for site-level data. It cannot identify actual high-loss fields.
The [variance derivation](variance.md) explains the distinction and
why the observed four-replicate interaction share can be misleading.

### How stable is a matched ranking?

For cover crops minus nutrient management the expected matched TN
difference is +61.75 kg/yr. The [analytical ranking](ranks.md) gives
52.05% positive differences under independent responses and 62.50%
under linked responses. The simulations give 50.69% and 63.63%,
respectively. Precision improves with more distinct shared draws.
The nested checks reuse draws, so the successive estimates are dependent.
A horizontal reference line is a mathematical answer for that assumed
distribution. It cannot establish field performance.

### Separating the two annual formulations

The [model comparison](../../../scripts/east_fork_demo_models.py)
runs both deterministic annual formulations and two intermediate cases
on the same ten whole East Fork hosts (200.92 ha). Their cropped portions
and the Fivemile units are different footprints. The original host
inputs support a native PLET/RUSLE calculation. Reusing those inputs on
smaller crop fragments would require new soil, land use and runoff checks.

| Change from the preceding row | Leading TN reduction | Leading TP reduction | Leading TSS reduction |
|---|---|---|---|
| Begin with statistical rates and effects | Cover crops | Nutrient management | No-till |
| Remove subsurface treatment credit | Cover crops | No-till | No-till |
| Substitute PLET surface coefficients | Nutrient management | No-till | No-till |
| Use PLET/RUSLE source calculations | Nutrient management | No-till | No-till |

This sequence explains the change in the TN ranking. Surface-only TN
fractions are 0.35 and 0.30 for cover crops and nutrient management in
the statistical case, then 0.20 and 0.22 in the PLET case. With common
positive surface mass and no other credit, changing that mass alone
cannot reverse a ranking. Changes in kg/yr attributed to each step
depend on the order of substitution. The coefficients represent different
[management assumptions](../practices/field_evidence.md). The final
control delivers all calculated erosion. Compare [sediment delivery
assumptions](../transport/readme.md) before interpreting its large TSS
response. This internal comparison cannot establish agreement with an
external PLET implementation or observed loads.

## Files for further analysis

| Output | Use |
|---|---|
| `figures/east_fork.pdf`, four SVG files | Standalone vector figures for review and editing. |
| `pilot/summary.csv`, `pilot/paired.csv` | Full pilot, including sensitivity cases. Inspect `integrated`, simulation means, percentiles, MCSE and unresolved flags separately. |
| `variance.csv` | Integrated and empirical variance components for uniform matched and budget plans. Blank right-hand practice means a single program. |
| `rankings.csv`, `convergence.csv` | Exact sign probabilities and simulations for identical enrolled fields. Prefixes use 6, 12, 24, 48 and 96 parameter draws per independent block. |
| `models.csv` | 36 full-host results. Read surface and subsurface mass, effects, absolute reductions, ranks and successive changes together. |
| `pilot/fields.gpkg`, `pilot/inclusion.csv` | Join on pid after selecting one rule, constraint and practice. The frequency is simulated enrollment. |
| `evidence/`, `manifest.json` | Decisions, references, experiment definitions and run fingerprints. |

See the [pilot output dictionary](../pilot/readme.md#read-the-outputs)
for individual plans and evaluator replays. The [precision notes](../pilot/precision.md)
explain why an unresolved result or an all-zero sample needs care.
For publication, review external agreement, local observations, input
permissions and the model limitations listed in [D28](evidence.md#d28--reproducibility-and-release-review).
