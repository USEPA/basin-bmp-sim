# How much sediment reaches a grassed waterway?

Flow can bypass a waterway along its edges. These five studies vary the
fraction of the sediment in the contributing area that reaches the channel.
The packaged statistical model removes 40% of the contacting mass. This is
an illustrative assumption for checking the mass balance. Field conditions
and flow paths at the site are unknown.

## Run one case

From the repository root, choose a fresh output directory.

```bash
basin-bmp-run examples/east_fork/science/waterway/study_mixture.yaml outputs/waterway_mixture
basin-bmp-report outputs/waterway_mixture --diagnostics
```

Substitute another study file and choose a new output directory to compare
cases. Each study independently generates the same single CPS 412 inventory
from [strategy.yaml](strategy.yaml) and evaluates three aligned landscape
seeds. The inputs share the domain and outlet files in
[equal_budget](../../equal_budget/readme.md). No prior run is required.

| Study | Fraction of design mass contacting the channel | Mean avoided TSS over three draws, kg/yr |
|---|---|---:|
| [None](study_none.yaml) | Zero | 0.00 |
| [Full](study_full.yaml) | One | 222.21 |
| [Half](study_half.yaml) | 0.5 | 111.10 |
| [Beta](study_beta.yaml) | Beta with mean 0.5 and concentration 12 | 109.75 |
| [Mixture](study_mixture.yaml) | 20% chance of zero, otherwise beta with mean 0.625 and concentration 12 | 136.90 |

The last three cases have the same expected contact fraction of 0.5.
None of these three mixture draws had zero contact. The different sample
means illustrate sampling variability and say little about long-run
performance. The fixed cases intentionally repeat across all three seeds.
The report skips distribution plots for constant observations.

## Check the mass and cost

[Parcel 1553](parcels.gpkg) is the median by area of the 309 Fivemile
crop units. Its 8.8882 ha supplies 2,222.06 kg/yr of surface total suspended
solids (TSS) at the assumed 250 kg/ha/yr. The design intercepts at most
one quarter of that load, 555.51 kg/yr. With full contact, removal equals
10% of the whole unit's load. Outlet 1 accounts for this single source
with unit delivery.

In `report/diagnostics/index.json`, find the CSV for `bmp_exposure`.
The diagnostic columns split design mass into exposed and bypassed mass.
Removal plus residual must equal the original load. The reported export
change equals scenario minus baseline, so a negative change represents
sediment avoided.

The 35 ft channel extends one quarter of the unit perimeter. Its installed
footprint of 0.3711 ha costs **$3,617.62** at the FY 2025 Ohio scenario 2
gross rate of $3,944.73 per installed acre without checks. Charge that
footprint once, regardless of the contributing area or number of evaluations.
See the [cost source](../../practices/cost_inputs.csv) and the
[contact assumptions](../../fivemile/pilot/readme.md#surface-sediment-and-a-grassed-waterway).
