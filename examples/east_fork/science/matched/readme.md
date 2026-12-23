# Comparing three practices on the same ten East Fork fields

Hold the field list fixed to separate practice response from site
selection. Each study compares no-till (329), cover crops (340) and
nutrient management (590) on ten whole parcels using background loads
alone. [Livestock](../../livestock/readme.md) and [Fivemile crop units](../../fivemile/pilot/readme.md)
use different boundaries.

| Question | Statistical | PLET/RUSLE |
|---|---|---|
| What changes with fixed inputs? | [Fixed](study_statistical_fixed.yaml) | [Fixed](study_plet_rusle_fixed.yaml) |
| What changes with the full variable input set? | [Variable](study_statistical_variable.yaml) | [Variable](study_plet_rusle_variable.yaml) |
| What if load rates equal the means of the uncertain rates? | [Mean rates](study_statistical_mean_loads.yaml) | — |
| What if only those load rates vary? | [Vary rates](study_statistical_vary_loads_only.yaml) | — |

## Run one draw

From the repository root, use a fresh output directory.

```bash
basin-bmp-run examples/east_fork/science/matched/study_statistical_fixed.yaml outputs/matched_fixed
basin-bmp-report outputs/matched_fixed --diagnostics
```

The [329](strategy_329.yaml), [340](strategy_340.yaml) and
[590](strategy_590.yaml) strategies share eligibility, selection weights,
physical seed 42 and a ten-placement limit. Only the named practice has
positive weight. Verify the ordered hosts and total area (200.9175 ha)
after any edit. Equal seeds alone cannot guarantee a match. Costs use
[FY 2025 gross rates](../../statistical/stochastic/bmp_cost.csv).

With evaluation base seed 901, failures off, one parameter set and
one replicate per inventory, a negative change at outlet 1 means less
export. One draw checks the setup only.

The statistical mean-rate study uses a copy of the fixed parcel package
with only the three background rates and their notes changed. Integrating
the [variable curves](../../statistical/stochastic/parcels.gpkg) between
adjacent quantiles yields 34.5 kg TN, 2.8325 kg TP and 508.75 kg TSS per
hectare per year. Compare the last two rows to isolate load variation.
The full variable cases change other inputs as well.

## Reproduce the paired tables

```bash
set -e
python -m examples.east_fork.tools.cases matched outputs/matched --pairs 1
while IFS=, read -r study out; do
    basin-bmp-run "outputs/matched/$study" "outputs/matched/$out"
done < <(tail -n +2 outputs/matched/studies.csv)
python -m examples.east_fork.tools.cases matched outputs/matched --collect
```

The first command prepares the three ensembles shared by all six
studies. The loop runs them. The collector checks each input against
the retained study, then exports `inventories.json`, `statistical.csv` and `plet_rusle.csv`.
Without `--pairs`, preparation uses 24 draws per strategy,
432 annual evaluations in all. Detailed diagnostics can take substantial
disk space. Keep the checkout that the prepared studies reference.
To reuse the same placements and booked costs, add
`--replay path/to/inventories.json` to the preparation command. See the
[two-revision procedure](../../research/verification.md) for the decision
thresholds, matching rules and comparison steps.
