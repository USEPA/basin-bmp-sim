# East Fork source balance and delivery sensitivity

Outlet 1 represents 2,563 parcel sources covering 49,230.36 ha of a 129,457.25 ha domain (38.03%) and two illustrative animal operations. All TN reduction targets apply to this modeled subset. The remaining domain lacks a complete source budget. A whole-watershed comparison requires matching sources and monitoring locations.

## Reproduce the comparison

After [installation](../../readme.md#install), run the
[statistical control](science/balance/study.yaml) from the repository root.

```bash
basin-bmp-run examples/east_fork/science/balance/study.yaml outputs/balance_control
basin-bmp-report outputs/balance_control --diagnostics
```

For the six-case comparison, the [input preparation](tools/records.py)
generates the [cover crop ensemble](statistical/deterministic/strategies/cover_20.yaml)
once and supplies it as `inventory_source` to every study. Each one selects
inventory 1. Its 20 placements cover 393.39 modeled ha and cost $81,460.17
at the FY 2025 gross benchmark.

| Formulation | Parameterizations | Delivery assumptions |
|---|---|---|
| Statistical | Deterministic, stochastic | Unit control |
| PLET/RUSLE | Deterministic, stochastic | Unit control, HUC area |

Prepare the six inputs in a fresh directory.

```bash
python -m examples.east_fork.tools.cases balance outputs/balance
```

Run each row of `outputs/balance/studies.csv` with `basin-bmp-run` using
the [batch instructions](research/workflows.md#sources-matched-inventories-and-delivery).
Both paths in each row are relative to `outputs/balance`. After all six
runs finish, reconcile the 18 pollutant results and inspect one case.

```bash
python -m examples.east_fork.tools.cases balance outputs/balance --collect
basin-bmp-report outputs/balance/plet_rusle_deterministic_huc_area --diagnostics
```

Each case has a study, evaluation, formulation and scientific assets. You
can move the entire `inputs` directory, including `inputs/cover`, before
execution. Keep the paths fixed from execution through collection so the
reader can verify the plans. Each completed study sits beside `inputs`.
Find its detailed records in `runs/cover_20/stream.sqlite`.

The physical strategy starts from seed 42. The [evaluation](science/balance/evaluation.yaml) uses base seed 1234, recorded as `science_seed` in the CSV. The framework derives `evaluation_seed` from that root and the parameter-set, inventory and replicate IDs. For ID 1 on all three axes it is 4073432155321773930. Earlier direct evaluations used 1234 itself. The stochastic cases therefore illustrate new draws. A single draw cannot establish the expected difference between formulations. Preserve the full integer seeds and `inventory_sha256` as text during spreadsheet import.

- `source_balance.csv` contains six cases and three pollutant rows per case. Mass columns are kg/yr. Background surface plus subsurface equals field background after removing feedlot footprints. Add field manure export and direct feedlot runoff to obtain the untreated baseline. Subtract BMP removal to obtain the scenario export. The outlet columns come from the retained model responses. Positive treatment equals the negative of the reported change. Summed parcel loads and direct BMP removals independently check that balance.
- The erosion columns describe TSS from sheet and rill erosion and the TN or TP attached to it. The delivered erosion and urban surface columns are **subsets** of background surface mass. Adding them again would double count. Statistical inputs provide aggregate rates, so unobserved erosion and urban components are left blank. Statistical background splits use the configured fractions after accounting for animal sources.
- `huc_delivery.csv` gives the workbook acreage, drainage area in square miles and sensitivity ratio for each of 18 HUC12s. Keep the leading zero in the HUC ID when importing the CSV. The sensitivity modifies only the copied PLET parcel files in the prepared inputs.

## Transport boundary

The four original East Fork reference studies use the **unit delivery control**. Internal RUSLE delivery is one wherever RUSLE applies. Field-to-stream and stream-to-outlet coefficients are also one. This exposes gross source behavior and may greatly overstate export.

The **HUC area sensitivity** treats each workbook subwatershed as a separate drainage unit. It uses the workbook's total acreage for each HUC, including unmodeled land, as an illustrative drainage scale. Parcel area, summed selected cropland and the area of the entire East Fork domain would answer different questions. The 18 workbook areas span 14.89 to 42.69 square miles. All exceed 200 acres.

For each HUC, convert the workbook total from acres to square miles by dividing by 640. The [EPA PLET User's Guide, Appendix C, equations 20–23](https://www.epa.gov/system/files/documents/2024-10/user-guide-oct-24-update_final_508-full.pdf#page=53) gives the following large-area relation, using square miles in the power law.

```text
DR = 0.417662 × area_mi2^(-0.134958) − 0.127097
```

The resulting ratios range from 0.12455 to 0.16300. Each nonurban parcel inherits its assigned HUC's ratio. In this sensitivity the internal RUSLE step represents all assumed transport loss from eroded soil to the HUC outlet. It multiplies sheet and rill erosion once. The model calculates sediment-bound TN and TP from that delivered mass, soil percentages and enrichment. Further delivery factors stay at one. The balance uses the retained delivered rate directly. Dividing by the recorded positive delivery factor recovers gross erosion for comparison with the diagnostic RUSLE coefficients. This check excludes non-eroding sources and subtracts occupied feedlot area from field area. No additional downstream attenuation is assumed between HUC outlets and reporting outlet 1.

This lumped calculation cannot distinguish hillslope retention from stream deposition. It leaves groundwater, runoff chemistry, [category-based urban inputs](plet_rusle/rebuild.md), feedlots and manure unchanged. The statistical formulation lacks a separate RUSLE source. No HUC sediment adjustment is imposed on its aggregate rates. Both transport cases require local evidence before use in a watershed assessment.

## Deterministic checks

Annual masses in kg/yr for the same cover crops and 38.03% modeled source
area. Each column is rounded independently from the full-precision source
balance. A displayed difference can therefore vary by 0.1 kg/yr from the
displayed removal. The decimal place is for checking calculations and
implies no measurement precision.

| Formulation and delivery | Pollutant | Baseline export | BMP removal | Scenario export |
|---|---|---:|---:|---:|
| Statistical, unit | TN | 1,231,040.4 | 3,540.5 | 1,227,500.0 |
| Statistical, unit | TP | 64,071.7 | 89.5 | 63,982.2 |
| Statistical, unit | TSS | 12,307,564.8 | 59,007.9 | 12,248,556.9 |
| PLET/RUSLE, unit | TN | 960,654.2 | 1,208.2 | 959,446.0 |
| PLET/RUSLE, unit | TP | 259,196.9 | 140.9 | 259,056.0 |
| PLET/RUSLE, unit | TSS | 362,311,580.0 | 291,386.8 | 362,020,193.2 |
| PLET/RUSLE, HUC area | TN | 462,128.7 | 401.5 | 461,727.2 |
| PLET/RUSLE, HUC area | TP | 67,264.5 | 32.2 | 67,232.3 |
| PLET/RUSLE, HUC area | TSS | 50,733,123.5 | 39,305.2 | 50,693,818.3 |

### Why the numbers change

- Replacing the former zero groundwater inputs adds 208,510 kg TN/yr and 9,125 kg TP/yr to the deterministic background after footprint displacement. Updated runoff chemistry and the urban calculation change surface loads at the same time. Category-based urban TSS falls from 9,273,677 to 86,127 kg/yr. This accounts for the change in unit-delivery TSS.
- With unit delivery, 223,131 kg TP/yr is sediment-bound. The HUC sensitivity delivers 31,199 kg/yr of that component. The roughly 191,932 kg/yr difference accounts for the entire change in baseline TP export. Neither scenario constitutes calibration against monitored loads.
- For the statistical cases, shifting TSS to [surface transport](statistical/pathways.md) leaves baseline mass unchanged. The fixed cover crops remove 59,008 kg TSS/yr compared with 23,603 kg/yr under the former shared split. These rates reflect the chosen pathway efficiencies.

Regenerate physical inventories after [eligibility](eligibility.md) changes and rerun scientific evaluations after changing the source inputs. Historical target counts can reflect different hosts, rates and costs.
