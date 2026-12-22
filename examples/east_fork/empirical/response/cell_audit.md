# What reached the wetland cell?

The East Fork Conservation Innovation Grant (CIG) records show that
**20.92% of incoming TP reached the cell and the cell retained 6.58% of that
mass**. Their product is 1.38% of system inlet TP. This identifies the
contribution of the cell at this monitoring boundary. Detention and the
overflow channel require separate accounting. In the seven-parcel example
the corresponding cell-only scenario avoids **1.31 kg TP/yr at the host**.

For the area comparison and a check on annual net releases,
see [pool size and signed removal](../../science/wetland/readme.md#screen-pool-size-and-signed-removal).

## Reconstruct the monitoring record

Use the [EPA ORD workbook dated 17 July 2023](https://doi.org/10.23719/1529278)
([XLSX](https://pasteur.epa.gov/uploads/10.23719/1529278/UEFW-ConstructedWetlands_MSDataFile_17Jul2023.xlsx),
SHA-256 `6b1ee782d955b4358e8656b2a3da27a392b060ba7e1d1aca873e923e98afb54e`).
The [paper, Fig. 3 and Table 2](https://doi.org/10.2489/jswc.2024.00077)
and workbook describe the same project. Count it once. Use the field
worksheets separately from SWAT outputs, siting information and costs.

[Cell balances](cell_balance.csv) use stored daily load estimates, including
the workbook's processing of flows and concentrations. They are derived
quantities. A numeric load on a date does not establish that the chemistry
was sampled that day. Sum rows 3–1054 for 1 December 2014 through 17 October
2017. Dates agree in all three sheets with no duplicates or gaps, giving
1,052 days. Each selected load column has 1,052 numbers. Use ratios of
period sums. Year rows partition the pooled record. Only 2015 and 2016
are full calendar years. For comparison with annualized figures in the
workbook divide cumulative kg by 1,052/365.

| Sheet | Boundary and units | Date | TSS | TN | TP |
|---|---|---|---|---|---|
| `CIG_SysIN_DetOut_Loads` | System inlet S, kg/day | C | L | M | Q |
| Same | Estimated overflow B, kg/day | C | AI | AJ | AN |
| `CIG_wcINF-wcEFF_Loads` | Cell inlet I, kg/day | A | M | N | R |
| Same | Cell outlet O, kg/day | A | AL | AM | AQ |
| `CIG_SysIN_SysOUT_Loads` | System inlet U, kg/ha/day | C | M | N | R |
| Same | System outlet V, kg/ha/day | C | AJ | AK | AO |

Using column D from the cell and detention sheets, the ratio of summed
mean daily discharges is 25.61%. Water volume and constituent mass have
different ratios. The working contact fraction is I/S. The conditional
treatment coefficient is (I − O)/I. The cell contribution per unit of
system inflow is (I − O)/S.

| Constituent | I/S | Cell retention | Cell contribution | System by components | Split-stream check | Direct stations |
|---|---:|---:|---:|---:|---:|---:|
| TN | 25.12% | 25.32% | 6.36% | 27.98% | 2.86% | 8.18% |
| TP | 20.92% | 6.58% | 1.38% | 36.55% | 15.63% | 4.61% |
| TSS | 17.83% | 37.83% | 6.74% | 51.07% | 33.24% | 27.45% |

## Why the three system estimates differ

- **Component calculation.** The detention sheet reports (S − B)/S.
  Adding the cell contribution gives (S − B + I − O)/S. These quantities
  reproduce rows 4–6 of `CIGTreatmentSummary_Table 2` to rounding.
- **Split-stream check.** Column Z of the detention sheet subtracts cell
  inflow from system inflow. Column AA clips negative values on 158 days.
  For these constituents the resulting stream uses cell influent
  concentrations. If this stream is overflow, the two outputs are B and O,
  giving (S − B − O)/S. In that interpretation detention alone removes
  S − B − I. The component calculation is larger by exactly I/S because
  mass routed to the cell is also counted in the detention difference.
  Column AB of the cell sheet clips negative effluent flow on 47 days.
  Storage, flow timing, unmatched drainage and use of a proxy concentration
  limit the physical interpretation of a daily split.
- **Direct stations.** Compute 1 − V/U using the workbook's contributing
  areas of 135.8 and 190 acres. The note in AY5–AY6 of the system sheet
  flags downstream flow and local concentration issues. Treat this estimate
  as a diagnostic. Avoid substituting a common 77 ha denominator.

Resolve the overflow interpretation, contributing areas, rating curves
and storage balance with the data custodians before assigning a system
efficiency. The experiment uses none of the three system percentages.

## Does one year predict the next?

The [calendar check](cell_temporal_check.csv) compares the demonstration's
40% with the 2015 cell coefficient, each applied to **2016 cell inflow**.
The check uses the two complete years in sequence. It is a retrospective
same-site check. The all-period estimate includes 2016 and is excluded
from this comparison.

| 2016 cell removal, kg | Workbook I − O | Predicted at 40% | Predicted from 2015 |
|---|---:|---:|---:|
| TN | 31.98 | 54.72 | 31.95 |
| TP | −0.54 | 17.06 | 0.70 |
| TSS | 2,514.41 | 2,165.22 | 2,065.87 |

TN error falls sharply and TSS error grows. Both TP predictions miss a
small net release. With one check year per constituent, signed bias equals
the single prediction error and median absolute error equals its magnitude.
No predictive intervals or sampling-error estimates are available for
coverage testing. These records cannot establish transfer to another site.

## Run the cell-only sensitivity

From the repository root, use an unused output path.

```bash
basin-bmp-run examples/east_fork/empirical/cases/cell_mass.yaml outputs/cell_mass
basin-bmp-report --diagnostics outputs/cell_mass
```

The [formulation](formulation_cell_mass.yaml) places the same conditional
contact fraction on each eligible route. Divide I/S by the eligible mass
share of 0.70 for TN and TP, or 1.00 for TSS. This reproduces the observed
aggregate ratio while keeping deep bypass. This allocation across pathways
is assumed. The [coefficients](cell_coefficients.csv) apply only to
contacted mass. The reported performance includes the conditions observed
during monitoring, so added failure probability is zero. The seven-parcel
example represents a different site and design.

The [four landscapes](cell_outcomes.csv) use the original seeds and placement.
For each constituent multiply host baseline by I/S and then by (I − O)/I.
Each result matches host mass avoided within 0.0000001 kg/yr. Upper-point
change is zero. The lower point receives 80% of nutrient and 60% of solids
changes. Keep these nested points separate.

| Mean TP avoided at host, kg/yr | Treatment | Contact |
|---:|---|---|
| 12.53 | Demonstration coefficient 40% | Variable by source |
| 2.07 | Rounded cell coefficient 6.6% | Same variable draws |
| 1.31 | Workbook cell coefficient 6.576% | Fixed aggregate TP ratio 20.92% |

The final step changes both contact and coefficient rounding. It does
not estimate a pure contact effect. The first two cases are described in
the [response guide](readme.md).
