# Missing treatment and missing sources

A program can miss an area that is present in the model. Alternatively,
the area may be missing from the livestock inventory itself. L6 changes
enrollment. L7 keeps a treatment plan fixed and removes the Headwaters
swine stock from the calculation.

```bash
basin-bmp-run examples/east_fork/livestock/study_coverage.yaml outputs/east_fork/livestock_coverage
basin-bmp-report --diagnostics outputs/east_fork/livestock_coverage
basin-bmp-run examples/east_fork/livestock/study_inventory.yaml outputs/east_fork/livestock_inventory
basin-bmp-report --diagnostics outputs/east_fork/livestock_inventory
```

## L6. What does the treatment program miss?

All three regional sources contribute in every draw. Each partial program
omits both CPS 313 and CPS 590 in the named region. The full program covers
all eligible sources and receivers. These programs have different sizes
and no price constraint.

| Program | TN avoided (kg/yr) | TP avoided (kg/yr) | TP remaining (kg/yr) |
|---|---:|---:|---:|
| `miss_headwaters` | 673.57 | 128.40 | 737.33 |
| `miss_cloverlick` | 1,897.26 | 381.57 | 484.15 |
| `miss_backbone` | 2,360.46 | 472.42 | 393.30 |
| `combined` | 2,465.65 | 491.19 | 374.53 |

For each region, the full benefit minus the benefit when the region is
missed reproduces its [L4 single-region benefit](treatment.md). This
identity depends on the disjoint receiver groups and unit delivery.

## L7. What does an incomplete inventory hide?

Compare `miss_headwaters` across the two studies. The plan treats Cloverlick
and Backbone in both. L7 sets the omitted group's animal count to zero and
keeps the area, weather, other cohorts and field assignments fixed. Its
zero-background footprint carries no displaced load. The missing swine
contribute neither direct release nor field export.

| Inventory | TP before (kg/yr) | TP remaining (kg/yr) | TP avoided (kg/yr) | Share avoided |
|---|---:|---:|---:|---:|
| All three regions | 865.72 | 737.33 | 128.40 | 14.8% |
| Headwaters swine omitted | 224.20 | 95.80 | 128.40 | 57.3% |

Use `metrics.TP_export.total` in each decision report. Calculate the share
as −100 times `change.mean` divided by `baseline.mean`. This ratio of means
changes even though the absolute benefits match draw by draw. The control
`current` in L7 confirms the smaller starting inventory. The omission is a
sensitivity to a documented regional class. It supplies no head count,
coordinates or probability for the unlocated cattle record.
