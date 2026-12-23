# How much does the practice response change the answer?

How much pollutant reaches treatment, and how much of that mass does
the practice remove? The [basis table](basis.csv) defines each denominator.
Compare the three alternatives below with their own references, holding
placements, prices and seeds fixed.

## Cover crops and shallow phosphorus

[Hanrahan et al. (2021)](https://doi.org/10.1016/j.jenvman.2021.112910)
compared 40 north-central Ohio fields. The cover crop group had lower
monthly tile nitrogen loads on average. Monthly tile total phosphorus
(TP) showed no detectable average difference. Annual tile TP was higher
in that group. Tile drainage is only an analogue for the modeled shallow
route. The comparison motivates testing a weaker response. It cannot
establish zero annual effect or a local probability distribution.

[Weak response](weak_shallow_tp.csv) shifts only the [cover crop (340)
shallow TP interval](../../equal_budget/bmp_efficiency.csv) from [−0.10, +0.30]
to [−0.20, +0.20]. Both span 0.40. Negative removal increases export.
Centering this scenario on zero cuts mean TP avoided from 123.04 to
99.31 kg/yr. Joint nutrient hits (at least 2,000 kg TN and 100 kg TP avoided
per year) fall from 11/16 to 6/16 under uniform offers. The weak case’s
`all_targets` also requires 40,000 kg/yr less suspended sediment.

For a hand check, send 100 kg TP to a functioning practice, split 30 kg
surface, 40 kg shallow and 30 kg deep. At coefficient midpoints, removal
falls from 17.5 to 13.5 kg. The difference is 0.10 times the shallow load.
A failed placement retains 25% of its effect in this example, giving a
1 kg difference for the same load. The evaluation samples a 5–25% failure
probability per response profile. Keep it unchanged. If local observations
already include failures, estimate performance on that basis once.

The [deep TP case](../../fivemile/study_deep_bound.yaml) keeps deep mass
in the budget but limits treatment credit. Distinguish timing of new
applications from sustained rate changes and long-term soil P drawdown.
Other coefficients stay fixed.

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

The [Clermont RCPP design](https://oeqrecycle.clermontcountyohio.gov/ftp/OEQ/RCPP%20EOF%20Addendum%202024/ClerCo_RCPP_PSP%20updated%202024.pdf#page=4)
identifies EOFWN and EOFWS. Paired loads, treatment dates and rating
curves remain unverified. Flag household and poultry inputs at EOFWN.
Fit the pretreatment relationship using matched storms and complete
years. Separate joint practice changes from cover crops alone.

## Wetland cell and whole system

[Nietch et al. (2024), Table 2](https://pmc.ncbi.nlm.nih.gov/articles/PMC11235211/)
report removal over 2.88 years at a 77 ha catchment with an in-channel
detention area and wetland cell. The cell removed 6.6% of the TP entering
it. The whole system removed 37% of its incoming TP. About 26% of the
catchment's water entered the cell. That volume fraction cannot specify
pollutant mass contact.

[Wetland evidence](wetland_evidence.csv) separates observed and assumed
fractions. The [seven-parcel example](../../science/wetland/readme.md)
has a 2.399 ha pool for 45.85 ha contributing, versus 0.20 ha for the
measured project's entire treatment area. Both alternatives keep deep
bypass and zero failure.

- The [coefficient case](formulation_cell.yaml) applies [rounded cell removal](cell_transfer.csv)
  equally to active routes, assuming equal efficiency. At the host,
  70% of TN and TP and all TSS are eligible. Mean contact is
  (1 − 0.20) × 0.625 = 0.50. For TP, 0.70 × 0.50 × 0.066 = 0.0231
  of upstream mass removed before delivery. Count this removal once.
- The [mass case](formulation_cell_mass.yaml) uses [full-precision removal](cell_coefficients.csv)
  and pollutant-specific contact. The [workbook audit](cell_audit.md)
  compares three system boundaries. Account for detention separately.

## Run the three cases

From the repository root, use a fresh directory for each study and
reference. Run `basin-bmp-run <study> <output>`, then
`basin-bmp-report <output>`. For wetlands use
`basin-bmp-report --diagnostics <output>`. See the [catalog](../../studies.csv).

| Question | Study | Reference |
|---|---|---|
| Reduce shallow TP benefit | [Weak response](../cases/weak.yaml) | [Uniform offers](../../fivemile/study.yaml) |
| Transfer published cell efficiency | [Cell](../cases/cell.yaml) | [Variable contact](../../science/wetland/fivemile/study_variable.yaml) |
| Transfer measured aggregate contact and cell efficiency | [Cell mass](../cases/cell_mass.yaml) | Same wetland |

The [paired crop results](paired_checks.md) revisit EF-08 and EF-10.
For the wetland coefficient change, compare TP at the host before
and after multiplying by 0.066/0.40. Keep the third case separate
because it also changes the share reaching the cell.
