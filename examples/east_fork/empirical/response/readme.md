# How much does the practice response change the answer?

Two comparisons change a coefficient while keeping treatment contact fixed.
A third uses measured cell inlet and outlet loads to change both. All keep
the same placements, prices and seeds within a pair. The [basis table](basis.csv)
defines the mass exposed to each coefficient. The original studies keep
their inputs. These experiments test transfer assumptions.

## Cover crops and shallow phosphorus

[Hanrahan et al. (2021)](https://doi.org/10.1016/j.jenvman.2021.112910)
compared 40 north-central Ohio fields. The cover crop group had lower
monthly tile nitrogen loads on average. The authors detected no average
monthly difference in tile TP, and cumulative annual tile TP was higher
in that group. Tile drainage is only an analogue for the modeled shallow
route. The comparison motivates testing a weaker response. It cannot
establish zero annual effect or a local probability distribution.

[weak_shallow_tp.csv](weak_shallow_tp.csv) shifts only the CPS 340
shallow TP interval in the [reference input](../../equal_budget/bmp_efficiency.csv)
from [−0.10, +0.30] to a zero-centered interval of [−0.20, +0.20].
Both intervals span 0.40. Negative values increase export. The new
midpoint and retained width are scenario choices. Changing only this
route isolates the effect of the current credit for shallow TP.

For a hand check, send 100 kg TP to a functioning practice, split 30 kg
surface, 40 kg shallow and 30 kg deep. At coefficient midpoints, removal
falls from 17.5 to 13.5 kg. The difference is 0.10 times the shallow load.
A failed placement retains 25% of its effect in this example, giving a
1 kg difference for the same load. The evaluation samples a 5–25% failure
probability per response profile. Keep it unchanged. If local observations
already include failures, estimate performance on that basis once.

The [deep TP comparison](../../fivemile/study_deep_bound.yaml) changes
a different assumption. It leaves deep mass in the source budget and
limits how much of that mass a practice can affect. A short-term change
in fertilizer timing cannot automatically receive credit for legacy P.
Separate placement of new applications, a sustained rate change and
drawdown of soil P when choosing an intervention and time horizon.

Other crop inputs stay fixed for the following reasons.

| Practice and route | Interpretation and evidence needed |
|---|---|
| CPS 329 surface TP | The input spans 30–70% reduction. [Daryanto et al. (2017)](https://doi.org/10.2134/jeq2017.03.0121) found different responses for particulate and dissolved P. Match total P, slope, duration and previous tillage before replacing this range. |
| CPS 590 shallow TP | The 10–40% reduction applies to susceptible mass. At the midpoint and mean susceptibility, 0.25 × 0.50 gives 12.5% of the shallow load before failure. [Osterholz et al. (2024)](https://doi.org/10.1002/jeq2.20549) attributed about 5% of annual tile TP to recent applications. That source attribution leaves both the susceptible fraction and practice response unresolved. |
| Remaining crop coefficients | Each acts on its own pathway before the failure adjustment. Keep TN, TP and TSS separate. The model supplies no subsurface TSS in these runs. |

[King et al. (2025), section 5](https://doi.org/10.1002/jeq2.20675)
describe incorporation versus surface broadcast at ECB-WQ site B.
Across October 2015–September 2017 and October 2019–September 2021,
mean monthly **surface TP** changed from 24.2 to 19.2 g/ha on the impact
field and 18.8 to 27.5 g/ha on the control. The difference in changes
is (19.2 − 24.2) − (27.5 − 18.8) = −13.7 g/ha/month. The corresponding
dissolved reactive P change is −7.3 g/ha/month. This is one paired
comparison of placement. The records overlap the ECB-WQ data source.
Keep the comparison separate from a generic annual CPS 590 coefficient,
from tile response and from any independent holdout count.

The local evidence search identified the monitoring design. It did not
locate a completed site-paired load record with confirmed management
dates and usable ratings. For EOFWN and EOFWS in the
[Clermont RCPP monitoring design](https://oeqrecycle.clermontcountyohio.gov/ftp/OEQ/RCPP%20EOF%20Addendum%202024/ClerCo_RCPP_PSP%20updated%202024.pdf#page=4),
confirm treatment side and dates. Flag household and poultry inputs at EOFWN. Use matched storms, rating curves, complete
years and management histories. Fit the pretreatment relationship first,
then check departures after treatment. Where nutrient management and cover
crops changed together, keep their joint effect separate from CPS 340 alone.

## Wetland cell and whole system

[Nietch et al. (2024), Table 2](https://pmc.ncbi.nlm.nih.gov/articles/PMC11235211/)
report removal over 2.88 years at a 77 ha catchment with an in-channel
detention area and wetland cell. The cell removed 6.6% of the TP entering
it. The whole system removed 37% of its incoming TP. About 26% of the
catchment's water entered the cell. That volume fraction cannot specify
pollutant mass contact.

[wetland_evidence.csv](wetland_evidence.csv) separates the observed
component and system fractions from two calculated model checks.
In [cell_transfer.csv](cell_transfer.csv), apply the observed cell
constituent fraction equally to each active contact route in the
[seven-parcel demonstration](../../science/wetland/readme.md). The
monitoring study aggregated routes, so this equality is a transfer
assumption. Keep the example's deep bypass, variable contact and zero
failure probability. The assumed pool covers 2.399 ha for 45.85 ha
contributing. The measured project's entire treatment area was 0.20 ha.
The designs differ substantially.

The last two numeric columns give removal per unit of incoming upstream
mass in a hand calculation at the host, before downstream delivery. Use
70% eligible TN and TP or 100% eligible TSS, mean contact of
(1 − 0.20) × 0.625 = 0.50, and the appropriate removal coefficient.
For TP, 0.70 × 0.50 × 0.066 gives 0.0231. This calculation excludes the
detention area. Applying whole-system removal again would count retained
mass twice.
The [coefficient case](formulation_cell.yaml) uses the rounded values
in [cell_transfer.csv](cell_transfer.csv) with variable contact. The
[mass case](formulation_cell_mass.yaml) uses the full-precision
[cell coefficients](cell_coefficients.csv) with pollutant-specific
contact. The [ORD workbook audit](cell_audit.md) reconstructs the three monitoring
boundaries and tests contact explicitly.

## Run the three cases

Run each [standard reference](../../studies.md) and variation separately
in fresh output folders with `basin-bmp-run <study> <output>` followed by
`basin-bmp-report <output>`. For both wetland variations and the wetland
reference use `basin-bmp-report --diagnostics <output>`.

| Question | Study | Reference |
|---|---|---|
| Reduce shallow TP benefit | [Weak response](../cases/weak.yaml) | [Uniform offers](../../fivemile/study.yaml) |
| Transfer published cell efficiency | [Cell](../cases/cell.yaml) | [Variable contact](../../science/wetland/fivemile/study_variable.yaml) |
| Transfer measured aggregate contact and cell efficiency | [Cell mass](../cases/cell_mass.yaml) | Same wetland |

The [paired crop results](paired_checks.md) revisit EF-08 and EF-10.
For the wetland coefficient change, compare TP at the host before
and after multiplying by 0.066/0.40. Keep the third case separate
because it also changes the share reaching the cell.
