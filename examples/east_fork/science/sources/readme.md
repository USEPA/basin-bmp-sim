# East Fork source studies

Run one case from the repository root after installation. Each study uses
relative paths to the existing deterministic controls. Use a fresh output
directory for each run.

```bash
basin-bmp-run examples/east_fork/science/sources/study_managed.yaml outputs/source_managed
basin-bmp-report --diagnostics outputs/source_managed
```

| Study file | Annual formulation | Sources |
|---|---|---|
| [study_stat.yaml](../../livestock/study_stat.yaml) | Statistical | Background |
| [study_stat_animals.yaml](../../livestock/study_stat_animals.yaml) | Statistical | Background plus illustrative operations |
| [study_plet.yaml](../../livestock/study_plet.yaml) | PLET/RUSLE | Background |
| [study_plet_animals.yaml](../../livestock/study_plet_animals.yaml) | PLET/RUSLE | Background plus illustrative operations |
| [study_managed.yaml](study_managed.yaml) | Statistical | Pooled surface nutrient rates on the Fivemile crop footprint |

Each strategy uses the full 2,563-parcel domain and sets `max_placements`
to zero. CPS 340 provides the required practice definition. The generator
produces one empty inventory at zero cost. Baseline and scenario exports
therefore agree within each study. Compare baseline masses between studies
to isolate source differences. Outlet 1 uses unit delivery for this check.

The managed case shares the statistical strategy's geometry. Its
[parcel input](../../data/sources/managed_parcels.gpkg) uses the same geometry with explicit
pathway rates. The existing [transfer preparation](../../tools/delivery.py)
generated this file from the control parcels, the repeated crop intersections
and the pooled Coshocton rotation. The nine default pathway rates apply
everywhere except for the 618 surface TN and TP overrides on 309 hosts.

The [source tests](../../tests/test_sources.py) check independent water,
livestock, rainfall and sediment calculations. Run them from the repository
root with `python -m pytest examples/east_fork/tests/test_sources.py`.
For the six cover-crop cases that apply HUC delivery once to the erosion
source, use the [balance workflow](../../research/workflows.md).

See [source accounting](../../sources/readme.md) for the five-study
comparison, independent reconstruction and scientific limits.
