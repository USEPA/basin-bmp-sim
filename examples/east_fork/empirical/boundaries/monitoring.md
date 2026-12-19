# What changes between the two Fivemile crossings?

The six summer 2012 samples show **higher total phosphorus at the lower
crossing on all six dates**. The median paired increase was 0.0945 mg/L.
The sum of reported nitrogen components fell on four dates and rose on one.
The sixth direction is uncertain because of a reporting limit. Neither
pattern measures BMP performance. These sites integrate several sources,
and the samples lack paired discharge and a travel-time adjustment.

## Check the site before comparing concentrations

| Record | Water body | Drainage (mi²) | Use here |
|---|---|---:|---|
| FVM | Fivemile headwater | 3.28 | Headwater comparison only |
| 301895 | Fivemile at Blue Sky Park Road, river mile 2.3 | 8.30 | First member of each pair |
| M04S49 / FVC | Fivemile at Blue Sky Park Road, river mile 0.5 | 10.60 | Second member of each pair |
| M04S11 / EFB | East Fork mainstem at Blue Sky Park Road | 195 | Exclude from the tributary pairing |
| M04S08 / ELI | East Fork mainstem in Williamsburg | 237 | Regional context and potential reuse |

The Ohio EPA [2012 survey, Appendix Table A-1, printed pp. 49–50](https://dam.assets.ohio.gov/image/upload/epa.ohio.gov/Portals/35/documents/East_Fork_LMR_2014_app.pdf#page=51)
and [printed p. 16](https://dam.assets.ohio.gov/image/upload/epa.ohio.gov/Portals/35/documents/East_Fork_LMR_2014_app.pdf#page=18)
identify all three sampled locations with assessment unit 050902021102.
The shared identifier does not make them interchangeable. The
[2021 loading plan, Appendix A, pp. 34–37](https://dam.assets.ohio.gov/image/upload/epa.ohio.gov/Portals/35/tmdl/LAPs/Little%20Miami/EFLMR_LAP.pdf#page=34)
supplies the ORD codes and separately identifies EFB on the same road.

## Reproduce the pairs

1. Join the [tributary records](../../data/monitoring/chemistry_2012.csv)
   and [mainstem extract](mainstem_2012.csv) by reported date. Retain one
   result per site and date. All six dates from June 27 through September 12
   have one sample at each site. The tributary records agree with the
   source for dates, times, concentrations and the eight censored entries.
2. In [paired results](paired_2012.csv) subtract upper (301895) from
   lower (M04S49) for each tributary quantity. The two mainstem columns
   use Williamsburg minus M04S49. Preserve the reported clock times.
   The lower sample came 15–25 minutes **earlier** on five dates and
   20 minutes later on July 25. These are same-date contrasts only.
3. Use total Kjeldahl nitrogen (TKN) plus nitrate and nitrite as N
   (`nox_n`) to calculate `n_sum` in mg N/L. This is a calculated sum
   of reported components. Do not add ammonia or nitrite again.
   Keep any independently measured total nitrogen series separate.
4. A result below limit L lies in [0, L) for this screen. For lower
   interval [a,b] and upper [c,d], bounds on the difference are a−d
   and b−c. Parentheses in the CSV exclude the corresponding bound and
   brackets include it. `[]` at equal bounds is a detection on both sides.
   Limits reflect censoring alone. Laboratory error remains unquantified.

| Quantity | Median of six paired differences (mg/L) | Increase / decrease / tie / unresolved |
|---|---:|---|
| Total phosphorus | +0.0945 | 6 / 0 / 0 / 0 |
| TKN as N | −0.125 | 1 / 5 / 0 / 0 |
| Nitrate + nitrite as N | −0.030 | 2 / 3 / 1 / 0 |
| Sum as N | −0.140 | 1 / 4 / 0 / 1 |
| Total suspended solids | Between −5 and +5, both endpoints excluded | 2 / 1 / 0 / 3 |

Take the median separately over the six lower and six upper bounds.
On August 22 the nitrogen sum difference could be anywhere in
(−0.07, +0.03] mg N/L. For solids, both sites reported less than 5 mg/L
on three dates. Substituting half the limit would create three artificial
ties. TP at Williamsburg exceeded the lower crossing on just two dates.
A mainstem concentration cannot isolate the contribution of the reach
between the crossings.

## Do similar headwaters have the same concentrations?

[Three headwaters](headwaters.csv) meet a separate selection rule.
Include FVM and the two locations that Appendix A marks as having similar
soils, slopes and management. The three have the same rounded land-cover
shares, including 85% row crops. Median TP ranges from 410 to 603 µg/L,
and median TN from 1,375 to 1,465 µg/L. FVM has the highest median of
each. Appendix A reports concentrations without a harmonized site-period
or per-site sample count in the table. SRE and SRW are both on Sterling
Run. They cannot be assumed independent. Keep the 25th percentiles and
medians as context, separate from the six-date survey and from annual
mass per hectare. They do not identify the correlation of parcel loads.

## Check for prior use

[SWAT windows](swat_periods.csv) refer to the [October 2026 TMDL,
Tables 15–17 and §5.1.2](https://api.epa.gov/attains/documents/actions/21OHIO/OH-2026-001/230659#page=72).
The [2024 preliminary report, Tables 6–7](https://dam.assets.ohio.gov/image/upload/epa.ohio.gov/Portals/35/tmdl/EastForkLMR_PMR_Final.pdf#page=35)
also lists the upper windows. Read station IDs as text. These windows
screen for possible reuse. The two lower gages share a model-level
period, so the rows provide no count of independent data sets.

All six Williamsburg dates fall in the reported 2011–2014 upper
validation window. Check actual sample identifiers and later tuning
records before treating any site-period as independent. The
[final TMDL, Figure 23 and Table 18](https://api.epa.gov/attains/documents/actions/21OHIO/OH-2026-001/230659#page=77)
lists ELI in the figure, EFI for 11 02 in the table and ELI for 11 03.
The table also lists CLC for both 12 01 and 12 02. The final-report
crosswalk in the [station review](station_review.csv) retains these
questions. Neither code conflict can be settled from geography alone.
