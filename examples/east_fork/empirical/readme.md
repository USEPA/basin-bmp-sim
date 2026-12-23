# East Fork evidence and sensitivity results

These optional comparisons test whether the [main results](../studies.md)
change under other plausible inputs. Treat them as sensitivity checks.
The [parameter guide](../evidence/readme.md#from-evidence-to-inputs),
[evidence register](evidence.csv) and [source manifest](sources.csv)
trace each assumption. [Livestock runs](../livestock/readme.md) have a
separate [field record guide](livestock/readme.md).

## Folder guide

- Filter the [catalog](../studies.csv) to `suite = empirical` for
  [eight cases](cases/) and 505 annual evaluations. No archive is required.
- Follow `evaluation`, then `input_files.model_config` to locate shared inputs.
- [Saved tables](results/) and the [budget analysis](results/price_precision.md)
  provide checks against fresh outputs.

## What changed in the comparisons?

| Question | Result | Decision |
|---|---|---|
| [Can these runs test TMDL attainment?](boundaries/readme.md) | None of 18 study-location pairs matches the annual source and delivery boundary. The represented area through 11 02 is 56.26%. | Report avoided mass. Keep the teaching targets separate from allocations. |
| [Does field targeting represent the stations?](fivemile/readme.md) | The 309 crop units exceed the entire lower station drainage by 890 ha. All 48 full-area comparisons reconcile. | Retain 35, 61 and 75 as provisional groups. |
| [Does the payment matter?](results/price_precision.md) | The nutrient management advantage over no-till changes from +32.22 to −66.00 kg TP/yr at historical obligation ratios. Each leads in eight of 16 cases at either schedule. | Regenerate enrollment. The ranking remains unresolved. |
| [Can we improve loading rates?](loads/manage.md) | Four managed Ohio watersheds pass the strict joint screen. Pooling reduces held-out TP error while increasing TN error. | Preserve managed rates as alternatives. Keep tile, surface and unobserved deep flow distinct. |
| [Does transport affect the comparison?](loads/pathways.md) | Widening the surface TP split reduces no-till benefits from 351.99 to 305.03 kg/yr in these draws. | The sampled order persists. Two maps provide little precision. |
| [Why do the source models differ?](loads/plet/readme.md) | With one 20-placement plan the two PLET delivery settings yield 1,208 and 402 kg TN/yr avoided. Applying their surface response to statistical loads gives 590 kg/yr by arithmetic. | Compare response basis as well as erosion and delivery. |
| [What if shallow TP response is weak?](response/readme.md) | With uniform offers, cover crops avoid 99.31 instead of 123.04 kg TP/yr. Joint nutrient hits fall from 11/16 to 6/16. | Keep the applied mass and the treatment denominator explicit. |
| [How much TP reached the wetland cell?](response/cell_audit.md) | ORD data give 20.92% reaching the cell and 6.58% removal there. The corresponding model case avoids 1.31 kg TP/yr at the host, compared with 12.53 originally. | Use cell inlet mass for cell treatment. Account for detention separately. |

Across [eight independent blocks](response/paired_checks.md), weakening the
cover crop response reduced mean TP avoided by 23.17 kg/yr (Monte Carlo
SE 2.10) and joint hits from 73 to 45 of 128. The [original watershed
budget check](results/price_precision.md#what-changes-with-a-watershed-budget)
varies affordability with fixed plans.

## Run a case

After [installation](../../../readme.md#install), run from the repository
root. Choose a fresh output directory for each study. The
[catalog](../studies.csv) gives study and output paths, report flags and LF-normalized SHA-256 digests.
For the wider TP split, run the following.

```bash
basin-bmp-run examples/east_fork/empirical/cases/paths.yaml outputs/east_fork/empirical/paths
basin-bmp-report outputs/east_fork/empirical/paths
```

Use the report flags in the catalog. The wetland and managed
source cases use `--diagnostics` as in this example.

```bash
basin-bmp-run examples/east_fork/empirical/cases/cell_mass.yaml outputs/east_fork/empirical/cell_mass
basin-bmp-report --diagnostics outputs/east_fork/empirical/cell_mass
```

| Focus | Cases | Reference |
|---|---|---|
| Fivemile payment, TP split or shallow efficiency | [price](cases/price.yaml), [paths](cases/paths.yaml), [weak](cases/weak.yaml) | [Uniform budget](../fivemile/study.yaml) |
| Surface source on managed cropland | [group_b](cases/group_b.yaml) | [Pooled sites](../science/sources/study_managed.yaml) and [background](../science/sources/study_stat.yaml) |
| Matched land and equal budget | [matched_weak](cases/matched_weak.yaml), [block_weak](cases/block_weak.yaml) | [Matched L1P1E1](../fivemile/factorial/study_L1P1E1.yaml) and the uniform 340 and 590 arms of [EF-10](../fivemile/attainment/study_uniform.yaml) |
| Wetland coefficient and mass contact | [cell](cases/cell.yaml), [cell_mass](cases/cell_mass.yaml) | [Variable contact](../science/wetland/fivemile/study_variable.yaml) |

Open `report/decision_report.json` or, for independent blocks,
`report/replication_estimates.csv`. In the [means](results/sensitivity.csv),
`change` is scenario minus baseline. Negate it for avoided mass.
Compare untreated baselines for source-only cases.

Match [enrollment and nutrient hits](results/enrollment.csv) by the last
output directory name (`study_output`), strategy and location.
For the three unrestricted programs reuse monitoring at `all_crops`.
Masses match the original study, which also tests sediment. Do not
double-count overlapping locations or reused blocks.

## Reproduce the archived comparisons

R07, R08 and R10 are external ZIPs from 18 December 2026.
The [manifest](sources.csv) records their sizes and hashes.
Reproduce numerical results independently of archive metadata.

| Archive | Studies and checks |
|---|---|
| R07 · Control runs | Use [monitoring](../monitoring/study.yaml) for the three unrestricted programs. To verify equivalence, also run the [original](../fivemile/study.yaml). Match the 48 evaluations in the [price comparison](fivemile/readme.md#reproduce-the-checks), checking all three pollutants at `all_crops` and `1`. |
| R08 · Matched fields | Run [L1P1E1](../fivemile/factorial/study_L1P1E1.yaml) and [the weaker response](cases/matched_weak.yaml). Check 32 pairs in [the draw table](response/paired_draws.csv) using the [paired procedure](response/paired_checks.md#reproduce-these-contrasts). |
| R10 · Price comparison | Run the [uniform](../fivemile/attainment/study_uniform.yaml), [area](../fivemile/attainment/study_area.yaml) and [drainage](../fivemile/attainment/study_drainage.yaml) studies once each. Rebuild the [price summaries](results/price_precision.md#rebuild-the-checks) and reuse the uniform 340 and 590 reference results for [128 response pairs](response/paired_checks.md). |

Verify units, treatment order, seeds and pairing keys. The
[offline tests](../tests/test_evidence.py) check saved values and
source and endpoint mappings.

## What still needs local evidence?

- The [station record](boundaries/monitoring.md) lacks a matched,
  independent annual source budget. Verified drainage and field histories
  would change which land is eligible and how much load reaches each site.
- The [program comparison](fivemile/readme.md) lacks unique field-year
  contracts, renewal records, actual payments and implementation costs.
- The [crop response checks](response/readme.md) need paired treatment
  monitoring. For [livestock](livestock/readme.md), confirm animal days,
  management, manure destinations and nutrient balances. Release only
  aggregates that protect confidentiality.

Use the same baseline, nutrient form, pathway and area before changing an
input. Reserve entire studies, sites or periods for evaluation. Carry load
estimation error separately from Monte Carlo uncertainty. No independent
East Fork field or station calibration is claimed.
