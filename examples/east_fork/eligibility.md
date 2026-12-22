# East Fork field eligibility

## Cultivated treatment in the main watershed example

The [current EF-3 study](watershed/study_cultivated.yaml) keeps the full represented
footprint and splits crop-dominant hosts using the bundled 2024 Annual NLCD.
It uses class 82 within all 2,435 crop-dominant hosts, including IDs 1 and 3.
Of 40,418.34 ha mapped there, 40,418.22 ha on 2,428 units pass a provisional
one-cell area screen. The seven smaller crop units and the remaining background
stay in the load calculation. Repeated practices charge the same treated
area again. Use the union of treated units to report unique land.

See [source accounting and regeneration](data/watershed/readme.md) for
the split and [uncertainty](watershed/uncertainty.md) for the paired cases.
The Fivemile controls use their own crop masks. An administrative eligibility
list or field-level adoption record would supersede these geographic screens.

## Original controls

All seven historical control strategies retain 2,563 parcel sources and 2,512 downstream links. Selection weights are uniform within the eligible set. Each local `parcels.gpkg` stores the eligible `pid,cps` pairs in `field_eligibility_cover` (340). The stochastic statistical package also supplies `field_eligibility_mixed` (329, 340, 590). A missing pair prevents placement. It leaves source loads and drainage intact.

| Field placement decision | Parcels | Clipped area (ha) |
|---|---:|---:|
| Eligible crop-dominant sites | 2,433 | 48,017.37 |
| Keep two crop-dominant sites out of the placement pool | 2 | 16.40 |
| Exclude pastureland | 76 | 694.95 |
| Exclude forest | 28 | 235.14 |
| Exclude urban | 24 | 266.50 |
| Total modeled sources | 2,563 | 49,230.36 |

Both PLET `input_land_cover` tables identify 2,435 parcels with dominant 2024 NLCD class 82 (cropland). The four packages have matching parcel IDs and geometries. The controls retain the original placement pool by excluding parcels 1 and 3. Changing that pool would change which fields the same random draws select. Both parcels contribute their full background loads. The exclusions make no claim about livestock presence or suitability for treatment.

The eligibility tables describe the same fixed exclusions in `gpkg_contents`. Animal inventories play no role in selecting field hosts.

**Area limitation.** The stored class identifies the largest land-cover share. The source packages omit pixel fractions. The `parcel_huc.area_fraction` field measures spatial overlap with a drainage unit. It cannot identify crop acreage. Those controls assume full-host treatment and pricing on the remaining crop-dominant parcels, so 48,017.37 ha is a modeled host area and may overstate cropped area. For site-specific decisions, intersect current crop and field boundaries, exclude unsuitable or mixed hosts, or subdivide parcels and reconcile their loads and connectivity before generating inventories. Overlapping practices on one host do not add new hectares.

The tables ship ready to run. To regenerate them offline from the included classifications and fixed exclusions, run the following from the repository root. The first command updates the four local packages in place. It verifies matching land cover, parcel IDs and geometries before writing. Regenerate inventories after changes.

```bash
python utils/create_east_fork_eligibility.py examples/east_fork
python -m pytest examples/east_fork/tests/test_controls.py
```

The check covers each parcel and eligible pair, all original downstream links and all 70,210 placements in the study-selected inventories. It compares the treated host and cost quantity against the clipped parcel area. The repeated scientific evaluations of a single inventory share those placements.
