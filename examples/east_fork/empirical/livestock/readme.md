# What would support a site-specific livestock estimate?

Ten of eleven [East Fork records](../../livestock/readme.md) locate
activities within subwatersheds. Estimating releases requires verified
stock, drainage and manure destinations.

## Collect comparable records

Use the [record map](record_map.csv) to connect field observations
to [model inputs](../../../../docs/bundled_models/animal_feeding_operations.md).
Keep coordinates and original records private. Match operation and
field IDs, years and animal classes. Distinguish missing values from zeros.

1. Verify housing, exposed area, contributing drainage, existing practices
   and grazing. Record mean stock during occupied days. Count each
   animal-day in one management system.
2. Track collection, transfers, storage changes and nutrient mass before
   and after handling. Match applications to fields. Check for manure
   already included in background loads.
3. Match storm coverage and upstream inflows to flow and chemistry
   sampling times. See the [EPA barnyard example, section 7.7](https://www.epa.gov/sites/default/files/2016-06/documents/chapter_7_may_2016_508.pdf#page=64).
   Reserve independent sites or periods for evaluation.
4. Check [mass balances](../../livestock/treatment.md#where-does-the-mass-go)
   separately for nitrogen and elemental phosphorus. Field export is
   part of application. Sum only direct and field exports for water loss.

## Planning references and their limits

[Ohio State University Extension Bulletin 604, Table 1](https://agcrops.osu.edu/sites/agcrops/files/imce/fertility/bulletin_604.pdf#page=9)
gives daily fresh-manure nutrients per beef animal. High-energy and
high-forage diets yield 0.38 and 0.41 lb N at 750 lb, or 0.54 and
0.61 lb N at 1,100 lb. Corresponding P₂O₅ values are 0.14 and 0.21 lb
by weight class. Divide by [2.29](https://govdocs.nebraska.gov/epubs/U2300/T001-2006.pdf#page=96)
for elemental P. Actual rations and herd sizes remain unknown.

[Nebraska pen ratios](pen_comparisons.csv) divide mean runoff mass by
mean excretion per animal over the same feeding period. They measure
losses to collection basins. Ohio stream delivery remains unknown.

- [Kissinger, Erickson and Klopfenstein, Table 4](https://govdocs.nebraska.gov/epubs/U2300/T001-2006.pdf#page=89)
  (K06) reports N data for 96 summer and 96 winter pens. The ratios
  are 2.75% and 1.49%. The winter calculation uses 1.04 / 69.8 from the
  table, which differs from the 1.8% in the paper's summary.
- [Erickson et al., Table 3](https://govdocs.nebraska.gov/epubs/U2300/T001-2000.pdf#page=67)
  (E00) reports P for calf and yearling groups at two dietary P levels.
  Ratios range from 1.12% to 4.72%. Diet also affects excretion.

Shared sites or designs limit independence. Keep groups separate and
avoid weighting local scenarios by these trials.
