# East Fork source balance and delivery sensitivity

The same 20 cover crop placements avoid **291,387 kg of suspended solids
per year** under full PLET/RUSLE delivery and **39,305 kg** when sediment
delivery depends on drainage area. The difference comes from how much
eroded soil reaches the reporting point.

Outlet 1 sums 2,563 parcels (49,230.36 of 129,457.25 ha, 38.03%). Targets
apply to this subset. Explicit livestock and other missing sources need
separate accounting before comparison with a monitored watershed.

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

Keep inputs and runs together until collection. Each case directory beside
`inputs/` stores its records in `runs/cover_20/stream.sqlite`.
Physical seed 42 determines placement. The [evaluation](science/balance/evaluation.yaml)
uses base seed 1234 (`science_seed`). Parameter set, inventory and
replicate IDs of 1 yield `evaluation_seed` 4073432155321773930. Earlier
direct runs used 1234 itself. One stochastic draw cannot establish mean
differences. Import seeds, hashes and HUC identifiers as text.

- **`source_balance.csv`** contains three pollutant rows per case in
  kg/yr. Surface plus subsurface background equals baseline. Subtract BMP
  removal to obtain scenario export. Positive removal equals negative
  change. Check outlet totals against parcel loads and BMP removals.
- Erosion and urban runoff are **parts of surface mass**. Adding them
  again would double count. The statistical rates use configured pathway
  fractions and leave unobserved components blank.
- **`huc_delivery.csv`** records workbook acres, square miles and
  delivery ratios for 18 subwatersheds (HUC12s). Only the prepared
  PLET parcel copies change.

## Transport boundary

The four original studies use **unit delivery**. All modeled erosion
reaches the outlet, which can overstate export.

The **HUC area sensitivity** uses each subwatershed's total workbook
acreage, including unmodeled land. All exceed 200 acres. Divide acres
by 640 (14.89–42.69 square miles) and apply the large-area equation from
the [EPA PLET User's Guide, Appendix C, equations 20–23](https://www.epa.gov/system/files/documents/2024-10/user-guide-oct-24-update_final_508-full.pdf#page=53).

```text
DR = 0.417662 × area_mi2^(-0.134958) − 0.127097
```

Each nonurban parcel inherits its HUC's delivery ratio (0.12455–0.16300).
Apply the ratio once to gross sheet and rill erosion, then calculate attached
nitrogen and phosphorus from delivered sediment, soil composition and
enrichment. Divide delivered sediment by the positive ratio to check
gross erosion against RUSLE inputs on eroding land.

This single loss combines hillslope retention and channel deposition.
All subsequent delivery factors remain one. Groundwater, runoff chemistry
and [urban inputs](plet_rusle/rebuild.md) stay fixed. The statistical
model has no separate erosion term to adjust. Both cases need local
evidence before use in assessment.

## Deterministic checks

Annual kg at outlet 1 on the same plan. [Source values](empirical/loads/plet/ef4_loads.csv)
round independently, so differences may vary by 0.1 kg/yr. The PLET
TP and sediment credits assume [high tillage](#compare-two-huc-area-sources).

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
`ef4_area.csv` from the [EF-4 crosswalk](empirical/loads/plet/workbook_crosswalk.csv)
and [mapped areas](landscape/readme.md) without rerunning the model.
Sum HUCs for one area source at a time. This check keeps all 20 placements
and changes only the area in the delivery equation. Other transport
comparisons use ten hosts.

| Drainage area | Delivered sheet and rill sediment, million kg/yr | TN avoided | TP avoided | TSS avoided |
|---|---:|---:|---:|---:|
| Workbook | 50.647 | 401.54 | 32.19 | 39,305 |
| Mapped area within domain | 50.088 | 399.78 | 31.95 | 38,758 |

Reductions are kg/yr at outlet 1. [CPS 340](plet_rusle/deterministic/bmp_efficiency.csv)
assumes high tillage for TP and sediment benefits. Without verified
tillage histories, the `unverified` bound credits only TN.

Ten of 18 workbook areas differ by over 5% of mapped area. At Poplar
Creek, 11,340 versus 15,815 acres gives fractions of 0.1563 and 0.1438.
Changing area sources reduces delivered erosion by about 1.1%, much
less than switching from unit to HUC delivery.

Multiply delivered sediment by 0.0016 for attached TN or 0.000616 for
attached TP. Add unchanged runoff chemistry and apply the practice
coefficient to covered surface mass. The collector checks workbook
results against [EF-4](empirical/loads/plet/ef4_loads.csv). Independent
PLET output would test reproduction. Observations would test predictive
performance. The workbook supplies neither.
