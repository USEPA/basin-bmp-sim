# Fivemile monitoring inputs

The [primary Fivemile comparison](../../monitoring/readme.md) uses 309 fixed
crop units and provisional groups. The two CSV files document observations.
The annual evaluator reads neither CSV. It uses the [crop formulation](formulation_monitoring.yaml)
and [reporting package](reporting.gpkg). The [two instructional thresholds](../../monitoring/evaluation.yaml)
require 2,000 kg TN and 100 kg TP avoided per year across `all_crops`.
They apply to annual field exports at unit delivery. Neither threshold
comes from monitoring data or applies at a station. Suspended solids
remain a separate outcome.

## Public records

- [Station crosswalk](stations.csv) — Ohio EPA's [2021 Loading Analysis Plan, Appendix A](https://dam.assets.ohio.gov/image/upload/epa.ohio.gov/Portals/35/tmdl/LAPs/Little%20Miami/EFLMR_LAP.pdf#page=35),
  printed pages 35–37, gives the ORD identifiers, survey matches, drainage
  areas, row crop percentages and 25th percentiles and medians for total
  phosphorus (TP) and total nitrogen (TN) in µg/L. `LAP-` gives the page.
  The additional upper crossing comes from the 2012 survey (`A1-49`).
  Blanks mean a value or match was unavailable in the cited table.
- [Paired samples](chemistry_2012.csv) — Ohio EPA's [2012 inorganic water chemistry results, Appendix Table A-1](https://dam.assets.ohio.gov/image/upload/epa.ohio.gov/Portals/35/documents/East_Fork_LMR_2014_app.pdf#page=51),
  printed pages 49–50, PDF pages 51–52. These are the six shared dates
  for 301895 and M04S49. Keep the reported times and units (mg/L).
  TP, total Kjeldahl nitrogen, nitrate plus nitrite as N and total
  suspended solids are separate analytes. A `<` qualifier marks a
  reporting limit, with one such nitrogen result and seven for solids.
  Keep these censored values separate from detections. The survey and
  Appendix A summarize different sample sets. One mg/L equals 1,000 µg/L.

The Water Quality Portal gives coordinates and datums for
[301895](https://waterqualitydata.epa.gov/provider/STORET/21OHIO_WQX/21OHIO_WQX-301895/), [M04S49](https://waterqualitydata.epa.gov/provider/STORET/21OHIO_WQX/21OHIO_WQX-M04S49/),
[M04P04](https://waterqualitydata.epa.gov/provider/STORET/21OHIO_WQX/21OHIO_WQX-M04P04/), [200468](https://waterqualitydata.epa.gov/provider/STORET/21OHIO_WQX/21OHIO_WQX-200468/) and
[M04S08](https://waterqualitydata.epa.gov/provider/STORET/21OHIO_WQX/21OHIO_WQX-M04S08/). FVM uses its Appendix A coordinates. Its datum
is unspecified. The map assumes WGS84 for FVM. The screening projection
is WGS84 / UTM zone 17N (EPSG 32617). For NAD27 points the map applies
the approximate three-parameter shift from Clarke 1866 to WGS84
(−8, +160, +176 m along the three geocentric axes).

P04 (zero), CLC and ELI are reference records only. Verify local aliases,
sampling locations and dates before matching a project station. ELI at
Williamsburg is a mainstem location. The [2024 tuning crosswalk](../../transport/readme.md#d17--monitoring-and-output-checks)
has a separate EFI/ELI discrepancy. No livestock operation is assigned
to a station in this study.

## How the crop groups were constructed

The 309 crop units total 3,635.75 ha. Even the **entire** published
drainage area at FVC is only about 2,745 ha. Using all crop units as
the contributing area at FVC would overstate the land available.

1. For each Fivemile location, consider [parent polygons](../../statistical/deterministic/parcels.gpkg)
   within 500 m of the point, measured to the polygon in the projected map.
   Starting at each candidate, follow `parcel_down` upstream, retaining the
   starting polygon and all parents whose downstream links reach it.
2. Drop candidates whose combined full polygon area exceeds the published
   drainage area (1 mi² ≈ 259 ha). Only then intersect the upstream IDs
   with the 309 [crop IDs](../../equal_budget/parcels.gpkg). This preserves
   paths through parents without modeled crops.
3. Choose the remaining candidate with the most linked crop units at
   each point. The radius and preference for coverage are illustrative.
   Both can affect the result. The selected parent IDs lie on one path,
   giving the nested sets below.

| Group | Nearby record | Parent ID | Distance (m) | Units | Crop ha | Published drainage (mi²) |
|---|---|---:|---:|---:|---:|---:|
| `upper` | FVM | 2331 | 174.5 | 35 | 507.83 | 3.28 |
| `middle` | 301895 | 2361 | 473.1 | 61 | 754.23 | 8.30 |
| `lower` | FVC / M04S49 | 1500 | 313.8 | 75 | 840.35 | 10.60 |

In the GeoPackage, `public_sites` holds the reference points. The
`outlets` points label field groups on the map. `parcel_outlets` assigns
each crop unit to one or more groups with unit delivery. The crop package
retains the original empty `parcel_down` table. The parent network serves
only to select groups. The 75 rows in `lower_340` restrict eligibility for
the fourth program. The original programs use their original eligibility.

Before estimating station loads, confirm station identities and datums,
delineate the contributing areas, account for other sources and transport,
and match discharge and chemistry over a common period with high-flow
coverage. Reserve independent observations for evaluation.
