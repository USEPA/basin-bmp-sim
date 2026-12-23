# East Fork source studies

Compare annual **baseline** exports across these studies to see how the
source model or existing management changes the starting load. All 2,563
parcels deliver their full modeled exports to accounting outlet 1.

Run from the repository root with a fresh output directory.

```bash
basin-bmp-run examples/east_fork/science/sources/study_managed.yaml outputs/east_fork/science_sources_study_managed
basin-bmp-report --diagnostics outputs/east_fork/science_sources_study_managed
```

| Study file | Annual formulation | Sources |
|---|---|---|
| [study_stat.yaml](study_stat.yaml) | Statistical | Background |
| [study_plet.yaml](study_plet.yaml) | PLET/RUSLE | Background |
| [study_managed.yaml](study_managed.yaml) | Statistical | Pooled surface nutrient rates on the Fivemile crop footprint |

Each strategy requires a practice code (340) but allows zero placements.
An empty inventory costs nothing and leaves exports unchanged.

The [managed input](../../data/sources/managed_parcels.gpkg) retains the
statistical geometry and nine default pathway rates. The [transfer](../../tools/delivery.py)
adjusts only surface nitrogen and phosphorus on 309 hosts (618 overrides)
using the pooled Coshocton rotation on their repeatedly cropped area.

The [source tests](../../tests/test_sources.py) independently check water,
rainfall, nutrient and sediment calculations. Run them from the repository
root with `python -m pytest examples/east_fork/tests/test_sources.py`.
See the [balance workflow](../../research/workflows.md) for six cover crop
cases, including the PLET erosion adjustment, and [source accounting](../../sources/readme.md)
for the independent reconstruction. Combining [livestock](../../livestock/readme.md)
with these backgrounds could double count manure losses.
