# East Fork evidence and sensitivity results

Start with the [four introductory runs and three decision studies](../studies.md).
The cases below keep the original seven configurations, archived controls,
model code, and nominal budgets intact. Each optional configuration reuses
an existing comparison and runs directly with the installed commands.
The [evidence register](evidence.csv) links decisions to the supporting
tables. The [source manifest](sources.csv) identifies the original files.

## Folder guide

- [cases/](cases/) holds the 20 files you can pass to `basin-bmp-run`. The
  filename is the `case` in [cases.csv](cases.csv) followed by `.yaml`.
- The subject folders hold each evaluation, formulation and supporting
  evidence. Follow the case's `evaluation` path, then `input_files.model_config`.
  Some cases share an existing model or evaluation.
- [results/](results/) holds the saved comparison tables and
  [price and budget analysis](results/price_precision.md). Write fresh
  output under the catalog's `output` directories.

## What changed in the comparisons?

| Question | Result | Decision |
|---|---|---|
| [Can the original runs test TMDL attainment?](boundaries/readme.md) | None of 13 study-location pairs matches the annual source and delivery boundary. The represented area through 11 02 is 56.26%. | Report avoided mass. Keep the teaching targets separate from allocations. |
| [Does field targeting represent the stations?](fivemile/readme.md) | The 309 crop units exceed the entire lower station drainage by 890 ha. All 48 full-area comparisons reconcile. | Retain 35, 61 and 75 as provisional groups. |
| [Does the payment matter?](results/price_precision.md) | The nutrient management advantage over no-till changes from +32.22 to −66.00 kg TP/yr at historical obligation ratios. Each leads in eight of 16 cases at either schedule. | Regenerate enrollment. The ranking remains unresolved. |
| [Can we improve loading rates?](loads/manage.md) | Four managed Ohio watersheds pass the strict joint screen. Pooling reduces held-out TP error while increasing TN error. | Preserve managed rates as alternatives. Keep tile, surface and unobserved deep flow distinct. |
| [Does transport affect the comparison?](loads/pathways.md) | Widening the surface TP split reduces no-till benefits from 351.99 to 305.03 kg/yr in these draws. | The sampled order persists. Two maps provide little precision. |
| [Why do the source models differ?](loads/plet/readme.md) | With one 20-placement plan the two PLET delivery settings yield 1,208 and 402 kg TN/yr avoided. Applying their surface response to statistical loads gives 590 kg/yr by arithmetic. | Compare response basis as well as erosion and delivery. |
| [What if tile phosphorus response is weak?](response/paired_checks.md) | The introductory cover crop case falls from 123.04 to 99.31 kg TP/yr avoided, from 11 to 6 joint nutrient hits in 16 evaluations. | Keep the applied mass and the treatment denominator explicit. |
| [How much TP reached the wetland cell?](response/cell_audit.md) | ORD data give 20.92% reaching the cell and 6.58% removal there. The corresponding model case avoids 1.31 kg TP/yr at the host, compared with 12.53 originally. | Use cell inlet mass for cell treatment. Account for detention separately. |
| [What limits manure export?](livestock/climate/readme.md) | Changing rainfall leaves both teaching lots supply limited. Changing cattle weight and ration can remove that constraint on one lot. | Check production, collection and treatment reach before ranking facilities. |

The [independent block comparison](response/paired_checks.md) puts the
cover crop change in context. Across eight uniform-offer blocks, the
mean decrease in TP avoided is 23.17 kg/yr with Monte Carlo SE 2.10.
Joint nutrient hits fall from 73 to 45 of 128. The original [watershed
budget reanalysis](results/price_precision.md#what-changes-with-a-watershed-budget)
keeps the plans fixed and changes only their affordability.

## Run a case

From the repository root after [installation](../../../readme.md#install),
choose a row of the [optional case catalog](cases.csv). Use a fresh output
directory. Each row gives the configuration, output, report flags, scale
and SHA-256 digests with LF line endings. For example, run the wider TP
pathway case with these two commands.

```bash
basin-bmp-run examples/east_fork/empirical/cases/paths.yaml outputs/east_fork/empirical/paths
basin-bmp-report outputs/east_fork/empirical/paths
```

Use the report flags in the catalog. The wetland, livestock and managed
source cases use `--diagnostics` as in this example.

```bash
basin-bmp-run examples/east_fork/empirical/cases/cell_mass.yaml outputs/east_fork/empirical/cell_mass
basin-bmp-report --diagnostics outputs/east_fork/empirical/cell_mass
```

| Focus | Cases | Reference |
|---|---|---|
| Fivemile payment, TP split or shallow efficiency | [price](cases/price.yaml), [paths](cases/paths.yaml), [weak](cases/weak.yaml) | [Uniform budget](../fivemile/study.yaml) |
| Surface source on managed cropland | [group_b](cases/group_b.yaml) | [Pooled sites](../science/sources/study_managed.yaml) and [background](../livestock/study_stat.yaml) |
| Matched land and equal budget | [matched_weak](cases/matched_weak.yaml), [block_control](cases/block_control.yaml), [block_weak](cases/block_weak.yaml) | [Matched L1P1E1](../fivemile/factorial/study_L1P1E1.yaml) and the uniform 340 and 590 arms of [EF-10](../fivemile/attainment/study_uniform.yaml) |
| Wetland coefficient and mass contact | [cell](cases/cell.yaml), [cell_mass](cases/cell_mass.yaml) | [Variable contact](../science/wetland/fivemile/study_variable.yaml) |
| Livestock collection | [collection](cases/collection.yaml) | [Treatment](../livestock/study_treatment.yaml) |
| Local rainfall, diet, missing herds and treatment reach | [Ten cases and inventory analysis](livestock/climate/readme.md) | [Six original livestock cases](../livestock/treatment.md) |

Read `report/decision_report.json` for ordinary studies and
`report/replication_estimates.csv` for independent blocks. For the
[reported means](results/sensitivity.csv), change equals scenario minus baseline.
Negate it to obtain avoided mass. For source-only studies compare
untreated baselines instead. The [inventory table](results/enrollment.csv)
tracks costs and the count meeting both nutrient thresholds in the
introductory, price and weak cases. Keep overlapping locations and
reused blocks separate. Results describe the sampled conditions.

## What still needs local evidence?

- The [station record](boundaries/monitoring.md) lacks a matched,
  independent annual source budget. Verified drainage and field histories
  would change which land is eligible and how much load reaches each site.
- The [program comparison](fivemile/readme.md) lacks unique field-year
  contracts, renewal records, actual payments and implementation costs.
- The [crop](response/readme.md) and [livestock](livestock/readme.md)
  cases need paired treatment monitoring or operation balances. Preserve
  confidentiality and report only deidentified aggregate checks.

Use the same baseline, nutrient form, pathway and area before changing an
input. Reserve entire studies, sites or periods for evaluation. Carry load
estimation error separately from Monte Carlo uncertainty. No independent
East Fork field or station calibration is claimed.
