# Quality assurance for a study

Run the study and report it with the usual commands. QA collection works at
every retention level and requires no new YAML keys.

```bash
basin-bmp-run examples/independent/replicated_study.yaml outputs/qa_trial
basin-bmp-report outputs/qa_trial
```

Start with **`report/qa_findings.csv`**. Filter the status column to
`WARNING`, then read the message, unit and context. A blank replication
identifies an ordinary study or a result across independent replications.
A blank strategy identifies a comparison or a precision estimate. Check
the context for the left and right strategies in a contrast.

| Location | What to review |
|---|---|
| Each strategy's `summary.json` under `qa` | Evidence collected during execution, before any detailed results are discarded |
| `report/qa_findings.csv` | A flat table of checks, with observation counts, warnings, units, numerical results and context |
| `report/qa_report.json` | Structured results by study repeat, strategy and comparison, with any precision estimates |
| `report/report_manifest.json` | SHA-256 digests for both QA files alongside the main report files |

## Read the results

- **ERROR** stops the affected evaluation or publication. Review the exception.
  A failed batch rolls back its QA evidence together with the model results.
  Existing completed batches remain available under the normal resume rules.
  Changed software or inputs require a fresh output directory.
- **WARNING** identifies an assumption, result or comparison to review. No draw,
  inventory or strategy is removed because of a warning.
- **PASS** applies only to the stated check and tolerance.
- **INFO** supplies context, measurements or an explanation of missing evidence.

The study status gives precedence to warnings. Counts in the top-level report
refer to findings. A repeated numerical check has its own observation count,
counts by status, sum, minimum and maximum. Its context describes the first
occurrence at the highest severity. An extreme value can come from a different
observation. Counts do not establish statistical independence. Use a ratio of
mass sums for pooled exposure. A sum of annual masses over Monte Carlo draws
is not a physical load for a single year.

The framework collects these measurements in the worker handling an inventory
and merges them in inventory order at the checkpoint. Storage for a repeated
check is bounded by its code, regardless of the number of evaluations.
Use stable check IDs. A custom evaluator can call
`basin_bmp_sim.common.quality.check` during evaluation. A model that supplies
no evidence receives an informational finding. Legacy results also indicate
unavailable checks. Reporting uses verified summaries and does not rerun models.

## Check the sign before interpreting a difference

The default for matched evaluations and independent study comparisons is
**left minus right**. An outlet export of 80 kg/yr on the left and 90 kg/yr
on the right gives −10 kg/yr. Each individual strategy's change still equals
scenario minus baseline. A positive removal at the source can correspond to a
negative change at the outlet.

**Migration.** Previous versions of `compare_matched_evaluations` used right
minus left. To reproduce that direction, pass `contrast="right_minus_left"`.
Check the returned `contrast` or the contrast column in
`replication_estimates.csv` before combining results across versions.

## Choose the checks for your decision

| Question | Guide |
|---|---|
| Does net removal reconcile with the full parcel domain, each outlet and livestock budgets? | [Annual balances](qa_balance.md) |
| Which incoming masses encounter treatment, and could an input already include a modeled source or loss? | [Exposure, provenance and routing](qa_coverage.md) |
| Did strategies share the intended draws and spend comparable amounts? | [Experiment design, sampling and budgets](qa_experiment.md) |
| Would the same seed reproduce the same response in another execution mode? | [Optional evaluator replay](qa_replay.md) |
| Is sampling error small enough for comparing target and budget probabilities? | [Independent replication precision](qa_precision.md) |
| Are parcel rates and PLET depths plausible, and do controlled cases match known answers? | [Empirical bounds and numerical benchmarks](qa_benchmarks.md) |

For an initial regression run after installation, use the following command at the repository root.

```bash
python -m pytest tests -k "test_qa_ or independent_science_checks"
```

The checks verify accounting and stated assumptions. Local predictive validity
requires independent evidence with matching sources, reporting period, units
and spatial coverage. The supplied numerical cases use synthetic data.
