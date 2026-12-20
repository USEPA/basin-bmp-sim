# What would support a site-specific livestock estimate?

The [East Fork livestock experiments](../../livestock/readme.md) use local
inventory evidence to select scenarios. Ten of the eleven records have
coordinates. A point can identify a subwatershed for screening, but it
cannot establish an active feeding lot, a manure destination or a
measured release.

## Collect comparable records

The [record map](record_map.csv) links local observations to the
[annual model inputs](../../../../docs/bundled_models/animal_feeding_operations.md).
Keep locations and original records private. Use stable operation IDs,
years, animal classes and receiving-field IDs to connect records.
Distinguish missing observations from measured zeros.

1. Verify housing, exposed feeding areas, grazing time, existing practices,
   drainage and the area contributing runoff. Record the mean number of
   animals present during occupied days. Assign animal time to just one
   management system at a time.
2. Record annual collection, offsite transfers, storage changes and
   nutrient masses before and after handling. Match land application
   records to receiving fields. Reconcile them with any nutrient inputs
   already represented in field background loads.
3. Record storm coverage, upstream inflow and the timing of flow and
   chemistry observations. [EPA Chapter 7, section 7.7](https://www.epa.gov/sites/default/files/2016-06/documents/chapter_7_may_2016_508.pdf#page=64)
   gives a barnyard monitoring example. Reserve independent sites or
   periods for checking predictions.
4. Check nitrogen and elemental phosphorus separately. Reconcile
   production with offsite transfers, handling loss, application, direct
   runoff, direct treatment and residual mass. Field export is already
   part of applied mass. Report the direct and field pathways separately
   before summing their exports.

## Planning references and their limits

[Ohio State University Extension Bulletin 604, Table 1](https://agcrops.osu.edu/sites/agcrops/files/imce/fertility/bulletin_604.pdf#page=9)
gives fresh manure production per head for several beef classes.
At 750 lb the high-energy and high-forage diets give 0.38 and 0.41 lb
N/day respectively, with 0.14 lb P₂O₅/day. At 1,100 lb the corresponding
values are 0.54 and 0.61 lb N/day, with 0.21 lb P₂O₅/day. Divide P₂O₅ by
[2.29](https://govdocs.nebraska.gov/epubs/U2300/T001-2006.pdf#page=96)
to express elemental P. These planning values do not identify local
rations, herd sizes or uncertainty intervals.

The [Nebraska pen observations](pen_comparisons.csv) divide mean runoff
mass by mean excretion per animal over the same feeding period. They
describe losses to pen collection basins. They cannot establish the
fraction of annual manure nutrients delivered to an Ohio stream.

- [Kissinger, Erickson and Klopfenstein, Table 4](https://govdocs.nebraska.gov/epubs/U2300/T001-2006.pdf#page=89)
  (K06) reports N data for 96 summer and 96 winter pens. The ratios
  are 2.75% and 1.49%. The winter calculation uses 1.04 / 69.8 from the
  table, which differs from the 1.8% in the paper's summary.
- [Erickson et al., Table 3](https://govdocs.nebraska.gov/epubs/U2300/T001-2000.pdf#page=67)
  (E00) reports P for calf and yearling groups at two dietary P levels.
  Ratios range from 1.12% to 4.72%. Diet also affects excretion.

Keep these groups separate. They share sites or trial designs and do
not provide independent probability weights for the local inventory.
