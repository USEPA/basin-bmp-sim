# East Fork source balance and delivery sensitivity

Outlet 1 represents 2,563 parcel sources covering 49,230.36 ha of a 129,457.25 ha domain (38.03%). These runs omit explicit livestock sources. All TN reduction targets apply to this modeled subset. The remaining domain lacks a complete source budget. A whole-watershed comparison requires matching sources and monitoring locations.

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

- `source_balance.csv` contains six cases and three pollutant rows per case. Mass columns are kg/yr. Surface and subsurface background export sum to the untreated baseline. Subtract BMP removal to obtain the scenario export. The outlet columns come from the retained model responses. Positive treatment equals the negative of the reported change. Summed parcel loads and direct BMP removals independently check that balance.
- The erosion columns describe TSS from sheet and rill erosion and the TN or TP attached to it. The delivered erosion and urban surface columns are **subsets** of background surface mass. Adding them again would double count. Statistical inputs provide aggregate rates, so unobserved erosion and urban components are left blank. Statistical background splits use the configured pathway fractions.
- `huc_delivery.csv` gives the workbook acreage, drainage area in square miles and sensitivity ratio for each of 18 HUC12s. Keep the leading zero in the HUC ID when importing the CSV. The sensitivity modifies only the copied PLET parcel files in the prepared inputs.

## Transport boundary

The four original East Fork reference studies use the **unit delivery control**. Internal RUSLE delivery is one wherever RUSLE applies. Field-to-stream and stream-to-outlet coefficients are also one. This exposes gross source behavior and may greatly overstate export.

The **HUC area sensitivity** treats each workbook subwatershed as a separate drainage unit. It uses the workbook's total acreage for each HUC, including unmodeled land, as an illustrative drainage scale. Parcel area, summed selected cropland and the area of the entire East Fork domain would answer different questions. The 18 workbook areas span 14.89 to 42.69 square miles. All exceed 200 acres.

For each HUC, convert the workbook total from acres to square miles by dividing by 640. The [EPA PLET User's Guide, Appendix C, equations 20–23](https://www.epa.gov/system/files/documents/2024-10/user-guide-oct-24-update_final_508-full.pdf#page=53) gives the following large-area relation, using square miles in the power law.

```text
DR = 0.417662 × area_mi2^(-0.134958) − 0.127097
```

The resulting ratios range from 0.12455 to 0.16300. Each nonurban parcel inherits its assigned HUC's ratio. In this sensitivity the internal RUSLE step represents all assumed transport loss from eroded soil to the HUC outlet. It multiplies sheet and rill erosion once. The model calculates sediment-bound TN and TP from that delivered mass, soil percentages and enrichment. Further delivery factors stay at one. The balance uses the retained delivered rate directly. Dividing by the recorded positive delivery factor recovers gross erosion for comparison with the diagnostic RUSLE coefficients. This check excludes non-eroding sources. No additional downstream attenuation is assumed between HUC outlets and reporting outlet 1.

This lumped calculation cannot distinguish hillslope retention from stream deposition. It leaves groundwater, runoff chemistry and [category-based urban inputs](plet_rusle/rebuild.md) unchanged. The statistical formulation lacks a separate RUSLE source. No HUC sediment adjustment is imposed on its aggregate rates. Both transport cases require local evidence before use in a watershed assessment.

## Deterministic checks

Annual masses in kg/yr for the same cover crops and 38.03% modeled source
area. Each column is rounded independently from the [source
balance](empirical/loads/plet/ef4_loads.csv). A displayed difference can therefore vary by 0.1 kg/yr from the
displayed removal. The decimal place is for checking calculations and
implies no measurement precision.

| Formulation and delivery | Pollutant | Baseline export | BMP removal | Scenario export |
|---|---|---:|---:|---:|
| Statistical, unit | TN | 1,230,759.0 | 3,540.5 | 1,227,218.5 |
| Statistical, unit | TP | 63,999.5 | 89.5 | 63,910.0 |
| Statistical, unit | TSS | 12,307,589.8 | 59,007.9 | 12,248,581.9 |
| PLET/RUSLE, unit | TN | 960,372.1 | 1,208.2 | 959,164.0 |
| PLET/RUSLE, unit | TP | 259,125.1 | 140.9 | 258,984.2 |
| PLET/RUSLE, unit | TSS | 362,312,313.2 | 291,386.8 | 362,020,926.4 |
| PLET/RUSLE, HUC area | TN | 461,845.6 | 401.5 | 461,444.1 |
| PLET/RUSLE, HUC area | TP | 67,192.3 | 32.2 | 67,160.1 |
| PLET/RUSLE, HUC area | TSS | 50,733,225.2 | 39,305.2 | 50,693,920.0 |

### Why the numbers change

- The deterministic PLET/RUSLE background includes 208,511 kg TN/yr and 9,125 kg TP/yr from [groundwater](sources/readme.md). The HUC delivery adjustment leaves those loads and urban runoff unchanged.
- With unit delivery, 223,131 kg TP/yr is sediment-bound. The HUC sensitivity delivers 31,199 kg/yr of that component. The roughly 191,933 kg/yr difference accounts for the entire change in baseline TP export. Neither scenario constitutes calibration against monitored loads.
- For the statistical cases, shifting TSS to [surface transport](statistical/pathways.md) leaves baseline mass unchanged. The fixed cover crops remove 59,008 kg TSS/yr compared with 23,603 kg/yr under the former shared split. These rates reflect the chosen pathway efficiencies.

Regenerate physical inventories after [eligibility](eligibility.md) changes and rerun scientific evaluations after changing the source inputs. Historical target counts can reflect different hosts, rates and costs.

## Compare two HUC area sources

The [transport collector](transport/readme.md#run-the-comparison) writes
`ef4_area.csv`. This calculation reuses the [EF-4 workbook
crosswalk](empirical/loads/plet/workbook_crosswalk.csv) and the mapped
[HUC areas](landscape/readme.md). It adds no model runs. The table
describes the fixed 20-placement plan above, separate from the ten hosts
used for the other transport comparisons. Keep one area source at a time
and sum across HUCs. The two alternatives share every parcel and enrolled
hectare. Only the acreage entering the delivery equation changes.

| Drainage area | Delivered sheet and rill sediment, million kg/yr | TN avoided | TP avoided | TSS avoided |
|---|---:|---:|---:|---:|
| Workbook | 50.647 | 401.54 | 32.19 | 39,305 |
| Mapped area within domain | 50.088 | 399.78 | 31.95 | 38,758 |

All reductions are positive kg/yr at accounting outlet 1. The [CPS 340
table](plet_rusle/deterministic/bmp_efficiency.csv) explicitly conditions
the TP and sediment coefficients on high tillage. These columns assume
all enrolled fields qualify. Where tillage is unverified, the
`unverified` columns withhold both credits, leaving only TN. These are
bookkeeping bounds under those coefficients. Obtain pre-enrollment tillage
histories before assigning credit at the field level.

Ten of the 18 workbook areas differ by over 5% of mapped area. At Poplar
Creek, for example, 11,340 versus 15,815 acres gives delivery fractions of
0.1563 and 0.1438. Changing the area source reduces aggregate delivered
erosion by about 1.1%, small compared with changing from unit to HUC
delivery. For either area, multiply the delivered sediment by 0.0016
for attached TN or 0.000616 for attached TP, add unchanged runoff
chemistry, then multiply the covered surface amount by the practice
coefficient. The collector checks workbook-based avoided amounts against
[the retained EF-4 results](empirical/loads/plet/ef4_loads.csv).
Independent PLET output under matching inputs would test reproduction.
Independent sediment and nutrient observations would test predictive
performance. Neither comparison is available in the workbook export.
