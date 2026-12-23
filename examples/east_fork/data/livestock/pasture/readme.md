# L5. Which pasture practice reduces more nutrient export?

On the same 12.61 ha in Poplar Creek, prescribed grazing avoids more
nitrogen. Excluding livestock from streams avoids more phosphorus and
sediment. Both results assume the land qualifies for the practice.

## Run the comparison

Run the [study](../../../livestock/study_pasture.yaml) from the repository root.

```bash
basin-bmp-run examples/east_fork/livestock/study_pasture.yaml outputs/east_fork/livestock_pasture
basin-bmp-report --diagnostics outputs/east_fork/livestock_pasture
```

In `report/decision_report.json`, negate `change.mean` at `total` for
each strategy and metric to get avoided mass (kg/yr). Each fixed
evaluation starts from 982.17 kg total nitrogen (TN), 123.01 kg total
phosphorus (TP) and 123,023.65 kg total suspended solids (TSS) per year.

| Strategy | Treated ha | TN avoided | TP avoided | TSS avoided |
|---|---:|---:|---:|---:|
| `current` | 0 | 0 | 0 | 0 |
| `poplar_grazing` | 12.61 | 38.43 | 3.75 | 6,181.78 |
| `poplar_fencing` | 12.61 | 18.75 | 7.02 | 11,988.91 |
| `both_fencing` | 82.83 | 121.71 | 45.86 | 78,735.14 |

Extending fencing to Fivemile adds 70.22 ha and avoids another
38.85 kg TP/yr (difference of unrounded results). Fence lengths and
costs are unknown.

## How the inventory informs the study

Poplar Creek has one report of mixed pasture including sheep. Fivemile
has reports of rotational grazing and livestock support. Rotation
belongs in the baseline and earns no new credit there.

To reproduce the [screen](fields.gpkg), join `input_land_cover` and
`parcel_huc` in the [PLET layer](../../../plet_rusle/deterministic/parcels.gpkg)
by `pid`. Retain whole `pastureland` polygons in these subwatersheds.

| Reporting group | HUC12 | Parcels | Area (ha) |
|---|---|---:|---:|
| `poplar` | 050902021201 | 2 | 12.61 |
| `fivemile` | 050902021102 | 5 | 70.22 |

Annual NLCD 2024 class 81 includes hay. The Fivemile grazing point
falls outside the crop mask of a cropland-dominant parcel. No point was
moved to pasture. Verify grazing, stream access, existing management,
fence length and alternate watering on each parcel.

Where animals already lack stream access, fencing earns zero incremental
credit. For partial coverage sum avoided loads on eligible fields from
the detailed records. Area scaling assumes equal source rates.

## Model and response assumptions

The [formulation](formulation.yaml) retains [PLET/RUSLE inputs](../../../plet_rusle/rebuild.md)
for the seven fields. The two groups sum to `total`. Points label groups.
Unit delivery and no downstream links give field exports only. **Keep
these loads separate from watershed totals**, which include the same land.

[Efficiencies](efficiency.csv) use pastureland means from
[EPA's PLET BMP efficiency references, Table 1](https://ordspub.epa.gov/ords/grts/r/grtsadm/files/static/v287/BMP%20Efficiency%20References%20Doc%20082023.pdf#page=5).

- [Prescribed grazing, CPS 528](https://www.nrcs.usda.gov/sites/default/files/2022-11/PRESCRIBED%20GRAZING.pdf)
  reduces surface TN, TP and sediment by 41%, 23% and 33%.
- [Fence, CPS 382](https://www.nrcs.usda.gov/sites/default/files/2023-09/382_OH_CPS_Fence_2023_0.pdf)
  represents livestock exclusion here. The corresponding fractions are
  20%, 43% and 64%. An ordinary boundary fence would not justify this credit.

Apply these reductions to the whole surface load, using sediment
response for TSS. Groundwater receives no credit. Background chemistry
includes nonanimal sources. The study adds no explicit manure, animal
deposits or direct lot runoff and cannot isolate livestock's share.
[Tests](../../../tests/test_pasture.py) check coverage, totals and surface
response against the [workbook reconstruction](../../../empirical/loads/plet/workbook_crosswalk.csv).
