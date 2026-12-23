# East Fork field eligibility

A parcel can supply pollutant loads even if it cannot receive a practice.
Eligibility determines where a plan can place treatment. The area charged
depends on the study.

## Cultivated treatment in the main watershed example

[EF-3](watershed/study_cultivated.yaml) treats mapped cropland within
2,435 crop-dominant parcels, including IDs 1 and 3. The 2024 Annual NLCD
class 82 mask gives 40,418.34 ha. A provisional 900 m² minimum leaves
2,428 eligible units (40,418.22 ha). The seven smaller units and other
land still contribute background loads. Count the area once per
practice for cost and once per treated unit for unique hectares.

See [source accounting](data/watershed/readme.md) and
[paired comparisons](watershed/uncertainty.md). Fivemile uses its own
crop masks. Replace these screens with verified field and prior-use
records for local decisions.

## Original controls

The seven original strategies retain 2,563 sources and 2,512 drainage
links. In each `parcels.gpkg`, `field_eligibility_cover` lists eligible
parcel and practice pairs (`pid,cps`) for cover crops (340). The stochastic
statistical package adds `field_eligibility_mixed` for no-till (329),
cover crops and nutrient management (590). All eligible hosts have equal
selection weights.

| Field placement decision | Parcels | Clipped area (ha) |
|---|---:|---:|
| Eligible crop-dominant sites | 2,433 | 48,017.37 |
| Keep two crop-dominant sites out of the placement pool | 2 | 16.40 |
| Exclude pastureland | 76 | 694.95 |
| Exclude forest | 28 | 235.14 |
| Exclude urban | 24 | 266.50 |
| Total modeled sources | 2,563 | 49,230.36 |

Both PLET `input_land_cover` tables classify 2,435 parcels as cropland.
Excluding IDs 1 and 3 preserves the original seeded selections across all
four packages. These exclusions in `gpkg_contents` are independent of
livestock presence or suitability for treatment.

The controls treat and price whole parcels. Their 48,017.37 eligible
hectares can overstate cropland because the classification records only
the dominant cover. The `parcel_huc.area_fraction` field measures
drainage overlap and cannot identify planted area.

The tables are ready to use. To rebuild them offline, run these commands
from the repository root. The first checks land cover, IDs and geometry,
then **updates all four packages in place**. Regenerate inventories after
changes.

```bash
python utils/create_east_fork_eligibility.py examples/east_fork
python -m pytest examples/east_fork/tests/test_controls.py
```

The tests check every eligible pair and drainage link, plus treated
areas and costs for the 70,210 placements in the selected inventories.
Repeated evaluations reuse those placements.
