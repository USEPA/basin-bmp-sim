# EF-08 · How does uncertainty affect spread and ranking reversals?

Compare no-till (329),
cover crops (340) and nutrient management (590) on identical Fivemile
fields. The eight studies cross three assumptions while holding their
input means fixed. Each study uses the packaged statistical annual model
and reports long-term crop-source changes in kg/yr with unit delivery.

## Why the mean is a control

For one practice per unit with unit delivery the expected benefit is the
product of area, mean loading, expected failure multiplier and mean
pathway-weighted efficiency. The three switches vary independent factors
without changing those expectations. Every population contrast on **mean
avoided mass** in this design is zero. Differences in finite-run means
measure sampling variation. A large effect on spread or the probability of
crossing a threshold can coexist with this identity.

The [input check](../../tests/test_crops.py) integrates the TP load curves
and combines the coefficients by pathway. For both fixed and variable inputs,
590 has an expected advantage over 340 of
1.3 × 0.8875 × (0.215 − 0.175) = **0.04615 kg TP/ha/yr**, about 25.43 kg
on the four matched plans on average. The two-block sample actually favors
340. Look first at within-block dispersion and the paired reversals below.
For a mechanism that can alter expected benefit, see
[spatial dependence](../decisions.md) and [deep exposure](../deep.md).

## Run all eight studies

Use a fresh output location from the repository root after installation.
The [study catalog](../../studies.csv) supplies paths and expected counts.
Only the installed runner and reporter are required.

### PowerShell

```powershell
$studies = Import-Csv examples/east_fork/studies.csv | Where-Object { $_.scope -eq "factorial" }
foreach ($row in $studies) {
    basin-bmp-run $row.study $row.output
    if ($LASTEXITCODE) { throw "Failed study $($row.study)" }
    basin-bmp-report $row.output
    if ($LASTEXITCODE) { throw "Failed report $($row.output)" }
}
```

### Bash

```bash
set -e
while IFS=, read -r study output scope rest; do
    if [ "$scope" = factorial ]; then
        basin-bmp-run "$study" "$output"
        basin-bmp-report "$output"
    fi
done < examples/east_fork/studies.csv
```

## What changes?

Read the digits in the order **L**, **P**, **E**. For example,
[L1P0E1](study_L1P0E1.yaml) varies field loading and phosphorus
susceptibility with fixed pathway fractions. [L0P0E0](study_L0P0E0.yaml)
holds all three fixed. Each case uses the same sampled practice responses
and conditional failure settings. The evaluation draws a shared failure
probability between 5% and 25% for each response profile. That draw
overrides the formulation's zero default. The fixed case holds L, P and E
constant while retaining variation in field selection and practice outcomes.

| Factor | 0 · Fixed | 1 · Variable |
|---|---|---|
| L · Loading per hectare | 25 kg TN, 1.3 kg TP and 250 kg TSS per year | Persistent field rates drawn independently with those expectations. Field totals can change across maps. |
| P · Nutrient pathways | TN and TP split into 30% surface, 40% shallow and 30% deep mass | Surface fraction and shallow share of the remainder have beta means 0.30 and 4/7, both with concentration 8. Field mass is conserved. |
| E · Fraction of shallow TP susceptible to 590 | Half on each field | Zero with probability 0.20, otherwise a beta draw with mean 0.625 and concentration 12. The overall mean remains 0.50. |

The [crop controls](../../science/controls/readme.md) describe the inputs. The
[response table](../../equal_budget/bmp_efficiency.csv) applies the 590
shallow TP coefficient to susceptible mass only. This illustrative
interpretation of a fertilizer management change would double-count losses
if applied to a whole-field estimate that already includes them. Hydraulic
contact at [waterways](../../science/waterway/readme.md) and [wetlands](../../science/wetland/readme.md)
is a separate mechanism. Spatial sharing of field rates stays off.

## What stays paired?

Each study has two [independent replications](../../../../docs/independent_replications.md).
Within each replication three practices share two uniform field orders
drawn from 309 crop units. Each inventory is evaluated on two maps with
two shared response profiles per map and two conditional replicates. This
gives 96 evaluations per study and 768 overall. Each returns all three
pollutants. The same map seeds, response profiles, physical seeds and
evaluation coordinates recur across cases. Only the two independent
replications count toward precision.

The comparison holds enrolled land fixed across practices. At the
[county rates](../../equal_budget/payments.csv), 1,400 acres correspond
to caps of $25,410 for 329, $92,274 for 340 and $35,308 for 590. These
different limits enforce the same acreage goal using the standard budget
rule. A program stops at the first unaffordable whole field. Individual
charges round to cents. The example test checks the ordered field IDs
and the 1,400-acre stopping point across every published draw. Recheck
both after changing any rate, seed, eligibility rule or sample size.
Use the [equal-budget study](../../equal_budget/readme.md) for a common
public spending limit.

## Read the paired contrasts

Open `outputs/east_fork/factorial_L0P0E0/report/replication_estimates.csv`.
Select `TP_export`, location `1`, quantity `change`, left
`uniform_matched_329` and right `uniform_matched_590`. The framework
reports left minus right change, where change is scenario minus baseline.
This row therefore measures **TP avoided by 590 minus TP avoided by 329**.
A positive gap favors nutrient management. A single-practice change
has the opposite sign from avoided mass.

The standard report compares practices within each case. To compare the
cases, use the same row in each report and the seven signed columns of
[contrasts.csv](contrasts.csv). Each row of the matrix corresponds to one
study. The first three columns after the case name show the input switches.

1. Copy the eight gap means in case order into column L beside the matrix.
   In a spreadsheet, `=SUMPRODUCT(E2:E9,$L$2:$L$9)/4` in E11 gives the
   loading effect. Fill E11 right through K11. A positive
   sample contrast shifts the measured gap toward 590 even if the winner stays the same.
2. For paired precision, repeat the calculation separately for each
   corresponding entry in `replication_means` from each study's
   `report/replication_summary.json`. Calculate the sample standard deviation
   of the resulting block contrasts divided by the square root of the
   block count. With two blocks this equals half their absolute difference.
   Combining the eight individual errors as independent would lose pairing.
3. Compare signs across matched draws before counting ranking reversals.
   Exclude ties from strict reversals. Inspect the variance components
   for a block with, for example,
   `basin-bmp-report outputs/east_fork/factorial_L1P1E1/replications/1`.

A main effect averages variable minus fixed over the other four settings.
An interaction subtracts the mean of the four negative-sign cases from
the mean of the four positive-sign cases, using products of the individual
signs. A two-factor interaction is half the average difference of
differences. All seven terms apply to TP involving 590. For TN use L, P
and LP. The same terms apply to the 329 versus 340 TP gap because E
only affects 590. For surface-only TSS use L alone. Inactive terms should
be zero. Equal weights describe the experiment and carry no
local probability interpretation.

## Check the default results

With the supplied seeds, the four enrollment draws contain 46, 41,
37 and 52 whole fields. The mean advantage of 590 over 329 goes from
17.22 kg TP/yr in L0P0E0 to 26.29 in L1P1E1. Their respective Monte
Carlo standard errors (MCSEs) are 33.72 and 16.99 kg TP/yr.

The following contrasts use all eight cases. Each number describes a
change in the 590 minus 329 advantage in kg TP/yr. For example, varying
the pathways decreases the gap in the first block and increases it in
the second.

| Term | Block 1 | Block 2 | Effect | MCSE |
|---|---:|---:|---:|---:|
| L | −4.12 | 10.32 | 3.10 | 7.22 |
| P | −3.60 | 12.71 | 4.55 | 8.16 |
| E | −0.25 | 2.65 | 1.20 | 1.45 |
| LP | −0.50 | 6.92 | 3.21 | 3.71 |
| LE | 0.80 | 1.70 | 1.25 | 0.45 |
| PE | 0.31 | −0.38 | −0.04 | 0.34 |
| LPE | 0.31 | 0.12 | 0.22 | 0.10 |

Cover crops have the highest sample mean in every case. In L1P1E1
their lead over nutrient management is only 0.89 kg TP/yr with MCSE
11.69 kg TP/yr. Report this as a check on finite-sample variation.

Individual outcomes answer a different question. Use the framework's
retained evaluation records to match block, inventory, parameter set,
replicate, pollutant and location across cases. Check the seeds and the
inventory hash within each practice. Compare the unique best practice
in each draw against the same draw in L0P0E0. Treat differences within
1e-9 kg/yr as ties. For each draw subtract the reduction of the reference
mean winner from the largest realized reduction to measure foregone mass.
Average the indicators and mass differences within blocks before applying
the same contrast weights and precision calculation.

In L1P1E1 the top practice changes in 9 of 32 matched TP draws (28.1%,
MCSE 15.6 percentage points). The 590 versus 329 order reverses in 8 of
32. Using cover crops throughout leaves an average of 14.95 kg TP/yr
foregone relative to picking the best practice after seeing each outcome
(MCSE 11.82 kg TP/yr). These counts include conditional failures. They
do not estimate the probability of a long-term ranking change.

The two-block defaults allow a reproducibility check with one degree
of freedom for Monte Carlo error. Small mean effects can coexist with
substantial changes in spread. Increase the replication count consistently
across all eight studies before drawing conclusions about close rankings.
