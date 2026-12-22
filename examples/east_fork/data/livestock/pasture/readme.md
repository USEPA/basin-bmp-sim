# L5. Which pasture practice reduces more nutrient export?

On the same 12.61 ha in Poplar Creek, prescribed grazing avoids more
nitrogen and livestock exclusion fencing avoids more phosphorus under
the EPA planning assumptions below. Field eligibility and existing
management would determine whether either change is possible.

## Run the comparison

Run the [study](../../../livestock/study_pasture.yaml) from the repository root.

```bash
basin-bmp-run examples/east_fork/livestock/study_pasture.yaml outputs/east_fork/livestock_pasture
basin-bmp-report --diagnostics outputs/east_fork/livestock_pasture
```

In `report/decision_report.json`, find the strategy, metric and location.
The table gives the negative of `change.mean` at `total` in kg/yr. Each
strategy has one fixed evaluation. All use the same baseline of 982.17 kg
TN, 123.01 kg TP and 123,023.65 kg TSS per year.

| Strategy | Treated ha | TN avoided | TP avoided | TSS avoided |
|---|---:|---:|---:|---:|
| `current` | 0 | 0 | 0 | 0 |
| `poplar_grazing` | 12.61 | 38.43 | 3.75 | 6,181.78 |
| `poplar_fencing` | 12.61 | 18.75 | 7.02 | 11,988.91 |
| `both_fencing` | 82.83 | 121.71 | 45.86 | 78,735.14 |

The last two rows isolate the effect of extending fencing to Fivemile.
The additional 38.85 kg TP/yr reflects a much larger area. Costs and
fence lengths remain unknown.

## How the inventory informs the study

One local record describes mixed pasture with sheep in Poplar Creek.
Two in Fivemile describe rotational grazing and livestock support with
pasture animals. The reported rotation belongs in the baseline. The
study gives no additional grazing credit in Fivemile. Livestock support
alone establishes neither grazing intensity nor an exposed feeding lot.

The inventory identifies the two subwatersheds to examine. Their
[screened polygons](fields.gpkg) come from the
[East Fork PLET layer](../../../plet_rusle/deterministic/parcels.gpkg).
Join `input_land_cover` and `parcel_huc` by `pid`, select `pastureland`
and keep the entire original polygons in these two groups.

| Reporting group | HUC12 | Parcels | Area (ha) |
|---|---|---:|---:|
| `poplar` | 050902021201 | 2 | 12.61 |
| `fivemile` | 050902021102 | 5 | 70.22 |

Annual NLCD 2024 class 81 combines hay and pasture. The screen cannot
establish who farms these parcels or whether animals graze them.
The reported grazing point in Fivemile intersects a cropland-dominant
parent outside its crop mask. No point was moved to pasture. A field
survey should confirm grazing, animal access to streams and existing
management before estimating additional eligible hectares.
Confirm access by parcel, existing fences, feasible fence length,
alternate watering and whether grazing management has already changed.
Where exclusion is already effective or there is no access, the incremental
fencing benefit is zero. Until visits resolve eligibility, the full
screen and no eligible land give examples at opposite ends of coverage.
For partial coverage sum the actual eligible fields’ avoided masses from
the detailed records. Scaling by area alone assumes equal source rates.

## Model and response assumptions

The [formulation](formulation.yaml) reuses the [local PLET/RUSLE inputs](../../../plet_rusle/rebuild.md)
and retains the original parcel lookups for these seven fields. The
two groups partition `total`. Their point geometries label the groups.
The study uses unit delivery and no downstream links. Its totals describe
modeled field sources. They cannot predict monitoring station loads.
The same polygons already contribute to the broader watershed model.

The [efficiencies](efficiency.csv) use the pastureland means from
[EPA's PLET BMP efficiency references, Table 1](https://ordspub.epa.gov/ords/grts/r/grtsadm/files/static/v287/BMP%20Efficiency%20References%20Doc%20082023.pdf#page=5).

- [Prescribed grazing, CPS 528](https://www.nrcs.usda.gov/sites/default/files/2022-11/PRESCRIBED%20GRAZING.pdf)
  reduces surface TN, TP and sediment by 41%, 23% and 33%.
- [Fence, CPS 382](https://www.nrcs.usda.gov/sites/default/files/2023-09/382_OH_CPS_Fence_2023_0.pdf)
  represents livestock exclusion here. The corresponding fractions are
  20%, 43% and 64%. An ordinary boundary fence would not justify this credit.

These scenarios assume complete treatment of each selected field's
surface load and use sediment response for TSS. Groundwater receives
no credit. The study adds no direct feedlot runoff, explicit manure
application or livestock deposit to the pasture chemistry. It cannot
isolate the animal share of field losses. The [tests](../../../tests/test_pasture.py)
verify the polygon selection, coverage, reporting totals and surface-only
response against the [independent workbook reconstruction](../../../empirical/loads/plet/workbook_crosswalk.csv).
