# Does field selection matter more when nearby rates move together?

A plan covering several nearby fields can encounter a cluster of high
exports or a cluster of low exports. Compare the same enrolled units and
prices under three assumptions about the spatial distribution of each
pollutant's annual loading rate. Keep the practice responses, pathway
shares and marginal loading curves fixed.

| Parcel input | Assumption |
|---|---|
| `parcels_stochastic.gpkg` | Each unit draws its own rate from the common curve. |
| `parcels_neighborhood.gpkg` | Each unit takes its grid cell's draw with probability 0.7 and its own draw otherwise. |
| `parcels_regional.gpkg` | Every unit takes the same regional draw for a given pollutant and map. |

The [input builder](../../tools/land.py) assigns
each parent to one square using the area centroid of its entire retained
crop footprint in UTM zone 17N (EPSG:32617). Divide easting and northing
in metres by 1,000 and round each down. A centroid on a boundary belongs
to the cell to the east or north. The grid origin and 1 km width are
fixed before sampling. The width gives multiple groups within one HUC
while allowing nearby fields to share rates. The 309 units occupy 118
cells, including 28 with one unit and a maximum of seven units per cell.
The [pilot workflow](../workflows.md) writes each ID, cell and centroid
to `inputs/neighborhoods.csv`.
A centroid may fall outside a multipart footprint. Nearby centroids on
opposite sides of a boundary do not share a draw.

The [statistical model](../../../../docs/bundled_models/persistent_landscapes.md)
keys draws by pollutant and landscape seed. Under independent choices,
two units in a cell both use the cell draw with probability 0.7² = 0.49.
This is also their theoretical rate correlation across maps for the
common nonconstant curve. The choice illustrates intermediate sharing.
It can produce exact ties. Neither the grid size nor the probability
was fitted to local field exports. Identical rates still yield different
masses on fields of different areas.

Compare the spread among plans **within each map** as well as changes
in preferred strategies. The same seed preserves each case across plans.
Changing the sharing rule can change the realized regional mass. To study
redistribution at exactly equal total mass would require a separate design.
