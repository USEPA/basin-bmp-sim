# Which results can be compared with the East Fork TMDL?

The [watershed and crop studies](../../studies.md) can compare scenarios
within each study. Their outputs cannot establish the annual reduction
required at Ohio EPA's Fivemile Creek–East Fork assessment unit. The
[livestock studies](../../livestock/readme.md) also lack a verified link
between nutrient exports and delivery to a monitoring station.

- [Trace the contributing area](geography.md). The mapped parcel share
  is 56.26% across the eight contributing units, 46.38% in the local
  unit and 38.03% across the full domain. These are different denominators.
- [Compare paired stream samples](monitoring.md). Total phosphorus was
  higher at the lower Fivemile crossing on all six dates. The records
  support a concentration comparison only.

## Match a result to its source

Join [endpoints.csv](endpoints.csv) on the output directory name and
report location, both read as text. The 18 pairs cover seven studies, including the
three lead comparisons. Location 1 has a different meaning across studies.
The [decision IDs](../../evidence/decision_register.csv) point to the
[questions under review](../../evidence/interpretation.md). They do not
indicate approval of any input.

Target values are illustrative annual kilograms avoided. A zero means
no increase relative to the paired baseline. In livestock L2 this
applies to TN and TP from receiving fields only. Report direct runoff
and total export separately. Sum the three regional groups or sum
`direct` and `receivers` to check `total`. The two sums cover the same
sources. Neither is a delivered load at a stream station.
For each total nitrogen (TN), total phosphorus (TP) or total suspended
solids (TSS) target the corresponding report checks whether
scenario minus baseline is at most the negative of that value. Blank
cells mean no configured threshold or budget. Read the targets and
budget in the evaluation and study inputs. In Fivemile, the monitoring
study tests TN and TP at `all_crops`. The original three-program
control also requires at least 40,000 kg/yr less TSS. Nutrient management
meets the nutrient pair in 16/16 evaluations and all three targets in
0/16. Both use the same full-area loads. The Fivemile cap limits
enrollment across the program. Reporting seven groups does
not create seven budgets. In the watershed studies the budget checks
cost after placement. Neither cost nor an avoided-mass target represents
a TMDL allocation.

The three nested groups are provisional. For any one monitoring
evaluation, sum `upper`, `added_middle`, `added_lower` and `other_crops`
to check `all_crops`. Compare these disjoint terms separately for each
constituent and quantity. Adding the nested totals would count some
fields repeatedly. A nearby station key points to a drainage hypothesis.

## Read the final allocation

[Ohio EPA's October 2026 final report, §6.1](https://api.epa.gov/attains/documents/actions/21OHIO/OH-2026-001/230659#page=101)
and the [26 October approval](https://api.epa.gov/attains/documents/actions/21OHIO/OH-2026-001/230660)
identify the edition for [action OH-2026-001](https://owapps.epa.gov/expertquery/attains/actionDocuments?actionId=OH-2026-001).
See also the [federal decision](https://api.epa.gov/attains/documents/actions/21OHIO/OH-2026-001/230661).
Read HUC12, assessment unit and station codes as text to preserve zeros.
The retained “Draft” subtitle on the cover accompanies the date line
“Final October 2026”. The source for all final-report page locators
is AMS/2012-EFLMR-5, ATTAINS document 230659 (161 PDF pages, SHA-256
`9491ee3af5e4b744192cccb9ddb738baa96cf7f472bc9ad3cc3701dd3b95ab3a`).

[Reference and target concentrations](concentration_targets.csv) come
from [§5.2.1, PDF pp. 78–79](https://api.epa.gov/attains/documents/actions/21OHIO/OH-2026-001/230659#page=78).
For the 11 02 example, Ohio EPA reports 70% TP and 56% TN reductions
to meet its concentration targets of 0.077 and 0.707 mg/L. These
percentages describe the modeled distribution for this assessment unit.
The annual example cannot apply them directly to 309 crop units or to
six grab samples. The reference concentrations and their larger modeled
reductions serve a separate calculation of natural background.

[Allocations](allocations.csv) retain the published totals. Subtract
the five rounded components from each total to check the residual.
The differences of −0.01 kg TP/day and +0.02 kg TN/day are within
rounding precision. The point-source example on PDF page 102 includes
10 02, 10 03, 10 06, 11 01 and 11 02. Never sum these nested allocations.
The report's background category has a different definition from the
model's pre-treatment field loads.

The daily figures summarize allowable loads after adjustment against
the median of long-term monthly average concentrations. To specify a
reduction, obtain annual baseline and allocated distributions for the
same years, constituent, source class and contributing area. Reconcile
delivery, other sources and the outlet before subtracting. Multiplying
by 365 or scaling by the modeled 38.03% area cannot supply the missing
baseline. These two nutrient tables provide no target for TSS.

## Protect independent checks

[Station review](station_review.csv) uses keys from the existing
[station table](../../data/monitoring/stations.csv). Blank keys leave
unresolved or external records unlinked. Each row identifies a record
or a possible duplication, so rows cannot be counted as unique stations.
LAP and A1 locators use the [monitoring guide](../../data/monitoring/readme.md)
and its printed pages. FINAL locators use the October report's PDF pages
[75](https://api.epa.gov/attains/documents/actions/21OHIO/OH-2026-001/230659#page=75),
[77](https://api.epa.gov/attains/documents/actions/21OHIO/OH-2026-001/230659#page=77)
and [78](https://api.epa.gov/attains/documents/actions/21OHIO/OH-2026-001/230659#page=78).

The [tuning table](tuning_sites.csv) checks all 18 HUC12s in the
[earlier crosswalk](../../transport/monitoring.csv) against final Table 18.
The assignments agree, including three partial watersheds, one untuned
unit among them and no entry for 13 04. The latter absence does not
prove independence. [Calibration and validation windows](swat_periods.csv)
document prior model use at the three USGS gages. See [sample comparisons
and period checks](monitoring.md) for source tables and handling of
potential overlap.

No independent stream site-period has been established. Before fitting, record
station, datum, drainage, start and end dates, method, quality flags,
storm coverage, paired discharge, and use in prior model development.
Reserve whole independent sites or periods in advance. Keep reused
observations for consistency checks. Retain the six paired dates and
censoring flags in the [2012 survey](../../data/monitoring/chemistry_2012.csv).
Those concentrations alone cannot establish an annual mass.
