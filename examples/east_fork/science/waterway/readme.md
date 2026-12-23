# How much sediment reaches a grassed waterway?

The design covers one quarter of the field's sediment load. At 40%
removal of sediment that reaches the channel, **full contact removes
10% of field sediment**. Bypass reduces that benefit. These five cases
test the arithmetic under unverified site conditions.

## Run one case

From the repository root, choose a fresh output directory.

```bash
basin-bmp-run examples/east_fork/science/waterway/study_mixture.yaml outputs/waterway_mixture
basin-bmp-report outputs/waterway_mixture --diagnostics
```

Each study uses the same [CPS 412
installation](strategy.yaml), [domain and outlets](../../equal_budget/readme.md)
and three landscape seeds.

| Study | Fraction of design mass contacting the channel | Mean avoided TSS over three draws, kg/yr |
|---|---|---:|
| [None](study_none.yaml) | Zero | 0.00 |
| [Full](study_full.yaml) | One | 222.21 |
| [Half](study_half.yaml) | 0.5 | 111.10 |
| [Beta](study_beta.yaml) | Beta with mean 0.5 and concentration 12 | 109.75 |
| [Mixture](study_mixture.yaml) | 20% chance of zero, otherwise beta with mean 0.625 and concentration 12 | 136.90 |

Half, Beta and Mixture all average 50% contact in expectation. None
of the three mixture draws had zero contact. This small sample cannot
establish a ranking. The first three cases repeat fixed values, so the
report skips their distribution plots.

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
