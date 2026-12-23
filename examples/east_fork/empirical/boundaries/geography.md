# How much of the contributing area is represented?

Parcels cover **56.26% of the drainage through 11 02**. This includes the
local assessment unit and seven upstream HUC12s, even though only five
units appear in the discharger example. The [network table](nested_areas.csv)
lists the next downstream unit. A blank marks the endpoint.

| Geography | Mapped ha | Represented parcel ha | Represented share |
|---|---:|---:|---:|
| Full East Fork control domain | 129,457.25 | 49,230.36 | 38.03% |
| Eight HUC12s through 11 02 | 61,292.65 | 34,481.71 | 56.26% |
| Local 11 02 polygon alone | 11,033.69 | 5,117.14 | 46.38% |

The 309 Fivemile crop units occupy 3,635.75 ha inside 11 02.
These percentages measure area. Pollutant shares require loading
and transport data. This overlay leaves the model's routing unchanged.

## Reproduce the area check

1. Trace upstream from 11 02 using [Ohio EPA, June 2024, Table 13](https://dam.assets.ohio.gov/image/upload/epa.ohio.gov/Portals/35/tmdl/EastForkLMR_PMR_Final.pdf#page=54)
   and [October 2026 TMDL, Table 23](https://api.epa.gov/attains/documents/actions/21OHIO/OH-2026-001/230659#page=90).
   Keep the seven edges among the eight unique units and stop before
   11 03. Do not sum cumulative allocations at intermediate nodes.
2. Use the [existing landscape overlay](../../tools/land.py) and the
   [control geography](../../plet_rusle/deterministic/). Project the
   domain, HUC12 polygons and parcels to EPSG:32617. Clip to the domain
   and check HUCs for gaps or overlaps. Parcel areas must sum to their
   union within 1 m². Compare by parent ID for the statistical controls.
   The cultivated study splits hosts into crop and residual units.
3. Intersect the union of parcels with each HUC12. Divide projected
   square meters by 10,000. The 1,956 positive parcel–HUC intersections
   represent 1,753 distinct parcels. Sum intersected areas across the
   eight polygons before dividing by summed mapped area. Assigning whole
   parcels to their largest overlap would instead give 34,409.02 ha.
   The difference of 72.69 ha matters for area accounting. No parcel
   load is apportioned in this comparison.
4. Compare with [final Table 2, 2019 NLCD areas](https://api.epa.gov/attains/documents/actions/21OHIO/OH-2026-001/230659#page=21).
   The eight published areas sum to 151,349 acres. Multiplying by
   0.40468564224 ha/acre gives 61,248.77 ha. The projected sum is
   43.89 ha larger (0.072%). Keep both area definitions. The projected
   236.65 mi² is close to the [237 mi² at Williamsburg](https://www.waterqualitydata.us/beta/provider/NWIS/USGS-OH/USGS-03246500/).
   This is a scale check. Confirm the exact drainage polygons, station
   and model outlet before calculating any delivered load.
5. Count rows labeled discharge in [final Table 28](https://api.epa.gov/attains/documents/actions/21OHIO/OH-2026-001/230659#page=106)
   within this network. Exclude stormwater rows, including the separate
   stormwater row for a permit that also reports discharge. Eight
   dischargers span five units. The remaining three units still drain
   to the endpoint. These allocation counts do not establish actual
   discharges or the nonpoint contribution.
