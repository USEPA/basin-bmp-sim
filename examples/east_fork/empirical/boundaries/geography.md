# How much of the contributing area is represented?

The five assessment units listed in the individual discharger example
cover only part of the drainage network. **Eight** HUC12 polygons
contribute through 11 02, including its own polygon. Seven are upstream. The
[nested area table](nested_areas.csv) identifies the next downstream
HUC12 for each. The blank marks the endpoint of this calculation.

| Geography | Mapped ha | Represented parcel ha | Represented share |
|---|---:|---:|---:|
| Full East Fork control domain | 129,457.25 | 49,230.36 | 38.03% |
| Eight HUC12s through 11 02 | 61,292.65 | 34,481.71 | 56.26% |
| Local 11 02 polygon alone | 11,033.69 | 5,117.14 | 46.38% |

The 309 crop units in the Fivemile study cover a still smaller footprint
of 3,635.75 ha inside the local polygon. Each percentage in this table
describes **land area**. Without observed loading rates and transport it
cannot determine a contribution to an allocation. The statistical
study's common outlet still sums the full set of represented sources.
This screen makes no change to model routing.

## Reproduce the area check

1. Trace upstream from 11 02 using [Ohio EPA, June 2024, Table 13](https://dam.assets.ohio.gov/image/upload/epa.ohio.gov/Portals/35/tmdl/EastForkLMR_PMR_Final.pdf#page=54)
   and [October 2026 TMDL, Table 23](https://api.epa.gov/attains/documents/actions/21OHIO/OH-2026-001/230659#page=90).
   Keep the seven edges among the eight unique units and stop before
   11 03. Do not sum cumulative allocations at intermediate nodes.
2. Use the [existing landscape overlay](../../tools/land.py) and the
   [control geography](../../plet_rusle/deterministic/). Project the
   domain, HUC12 polygons and parcels into EPSG:32617. Clip each layer
   to the domain, check for gaps or overlaps in the HUC coverage, and
   check that the area of the union of parcels equals the sum of parcel
   areas within 1 m². The deterministic and stochastic statistical
   controls and the watershed fields have identical parcel geometry
   by ID to this overlay.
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
