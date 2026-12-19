# Where does a cover crop budget reduce phosphorus?

Suppose the priority is to reduce phosphorus from one part of Fivemile
Creek. Would limiting offers to that area also improve the total across
all 309 crop units? This optional [study](study.yaml) repeats the three
[Fivemile programs](../fivemile/readme.md) and adds a fourth. Only crop
units in the 75-unit `lower` group can enroll in `lower_only_340`.

The map shows one way to group crop sources near public monitoring sites.
The chart shows stream samples. **The groups have provisional boundaries.**
The model estimates changes in annual export from fields. It cannot
predict concentrations at these crossings from the available inputs.

![Four disjoint crop groups in Fivemile and six same-day pairs of total phosphorus samples at the Blue Sky Park Road crossings](fivemile.png)

## Run the comparison

From the repository root, use a fresh output directory.

```bash
basin-bmp-run examples/east_fork/monitoring/study.yaml outputs/east_fork/monitoring
basin-bmp-report outputs/east_fork/monitoring
```

Each program has a $87,990 payment cap. Enrollment stops before the first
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

Restricting cover crop offers increased the mean benefit inside `lower`
by 72.22 kg/year. It also removed the 98.34 kg/year mean benefit on
`other_crops`, leaving a **26.12 kg/year decrease** across all crop units.
Mean spending was $87,473 for unrestricted cover crops and $86,150 for
restricted offers. Check `evaluated_implementation` for field counts and
payments. Two enrollment draws are enough to illustrate the tradeoff.
They give little information about how often it will recur.

The columns overlap. To see where the change comes from, add only the
four disjoint groups on the map. For each draw and each constituent
(`TP_export`, `TN_export` or `TSS_export`), the following sums hold.

- `upper` + `added_middle` = `middle`
- `middle` + `added_lower` = `lower`
- `lower` + `other_crops` = `all_crops`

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

See [station records, sample data and group selection](../data/monitoring/readme.md)
for the source tables and what to verify before comparing model output to observations.

Check the [station records](../empirical/boundaries/monitoring.md) and [crop unit drainage screen](../empirical/fivemile/readme.md) before interpreting group totals.
