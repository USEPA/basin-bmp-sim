# Where does a cover crop budget reduce phosphorus?

Restricting cover crop offers to the 75 units in `lower` increased their
mean annual phosphorus reduction by **72.22 kg** but reduced the benefit
across all 309 crop units by **26.12 kg** in this [study](study.yaml).
The other [Fivemile programs](../fivemile/readme.md) allow enrollment anywhere.

The map groups crop sources near monitoring sites. Boundaries are provisional.
The chart shows observed stream concentrations. The model estimates annual
field exports and assumes all exported mass reaches the reporting group.

![Four disjoint crop groups in Fivemile and six same-day pairs of total phosphorus samples at the Blue Sky Park Road crossings](fivemile.png)

## Run the comparison

From the repository root, use a fresh output directory.

```bash
basin-bmp-run examples/east_fork/monitoring/study.yaml outputs/east_fork/monitoring
basin-bmp-report outputs/east_fork/monitoring
```

Each program has an $87,990 payment cap. Enrollment stops before the first
unaffordable whole field. The [evaluation](evaluation.yaml) combines two
enrollment draws, two load maps, two response profiles and two conditional
replicates per program. The 64 evaluations share draws across programs.

## Compare the same program at different scales

Open `outputs/east_fork/monitoring/report/decision_report.json`. Under
`strategies`, find each program and follow `metrics` → `TP_export` →
`lower` → `change` → `mean`. Negate the signed change to read **mean
total phosphorus avoided in kg/year**. These are results for the bundled
inputs and seeds.

| Program | Upper (35) | Middle (61) | Lower (75) | All crops (309) |
|---|---:|---:|---:|---:|
| No-till · `uniform_budget_329` | 29.97 | 67.63 | 75.56 | 351.99 |
| Cover crops · `uniform_budget_340` | 13.46 | 24.19 | 24.70 | 123.04 |
| Nutrient management · `uniform_budget_590` | 28.72 | 79.42 | 83.59 | 384.21 |
| Cover crops restricted to lower · `lower_only_340` | 41.65 | 82.44 | 96.92 | 96.92 |

The restriction eliminates 98.34 kg/yr of avoided phosphorus outside
`lower`. Mean payments fall from $87,473 to $86,150. See
`evaluated_implementation` for fields and payments.

Only two plans per program contributed to these means. At identical
expected loss and response per hectare, the 8.124 ha difference in treated
area implies just 8.124 × 1.3 × 0.8875 × 0.175 = **1.64 kg TP/yr** less
benefit on average over fresh draws. The simulated gap also reflects the
sampled maps and responses. Check [spatial risk](../fivemile/decisions.md)
and [deep loss](../fivemile/deep.md) before ranking programs.

The columns overlap. To see where the change comes from, add only the
four disjoint groups on the map. For each draw and each constituent
(`TP_export`, `TN_export` or `TSS_export`), the following sums hold.

- `upper` + `added_middle` = `middle`
- `middle` + `added_lower` = `lower`
- `lower` + `other_crops` = `all_crops`

## Count successes on the full crop area

The report’s `decisions.all_targets` uses **both nutrients** on `all_crops`.
Each evaluation must avoid at least 2,000 kg TN and 100 kg TP per year.
The last column adds 40,000 kg suspended solids per year to reproduce
the [three-target control](../equal_budget/evaluation.yaml) on the same
rows. Use inclusive thresholds on the negative of `change` for each metric.
These are illustrations for unit-delivery crop exports. They are unrelated
to regulatory attainment.

| Program | Mean treated ha | TN + TP per evaluation | TN + TP on conditional means | TN + TP + solids per evaluation |
|---|---:|---:|---:|---:|
| No-till | 1,944.69 | 16/16 | 8/8 | 16/16 |
| Cover crops | 537.08 | 11/16 | 5/8 | 11/16 |
| Nutrient management | 1,396.52 | 16/16 | 8/8 | 0/16 |
| Restricted cover crops | 528.96 | 7/16 | 3/8 | 7/16 |

For the eight conditional means, average each pollutant’s two repeats per
plan, map and response profile **before** testing both targets. Neither
count measures weather years. To reproduce the nutrient management row
from the retained results, run

```bash
python -m examples.east_fork.tools.comparisons attainment outputs/east_fork/monitoring/runs/uniform_budget_590 --tss 40000
```

Here nutrient management meets both nutrient targets in **16/16** evaluations
and all three targets in **0/16**. See the [reporting test](../tests/test_delivery.py)
and [independent blocks](../fivemile/attainment/readme.md).

## Read the monitoring evidence separately

Ohio EPA lists FVM and FVC on Fivemile Creek. In the 2012 survey the
two Blue Sky Park Road crossings were **301895** and **M04S49 (FVC)**.
The upper crossing, 301895, sits downstream of FVM. The upper crossing
on the chart therefore corresponds to the middle point on the map.

On the six paired dates, total phosphorus was higher at the lower
crossing each time. The sample medians were 0.3705 mg/L upstream and
0.4370 mg/L downstream. Samples were taken 15–25 minutes apart.
Differences can reflect flow, tributaries, timing and other sources.
They cannot establish the effect of an intervention or the annual load
between the crossings.

Check the [group definitions and samples](../data/monitoring/readme.md),
[station records](../empirical/boundaries/monitoring.md) and
[crop drainage screen](../empirical/fivemile/readme.md) before comparing
group totals to observations.
