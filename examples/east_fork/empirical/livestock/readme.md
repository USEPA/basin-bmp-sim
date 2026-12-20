# When does facility treatment avoid more mass?

Both synthetic lots exhaust their uncollected supply for both nutrients.
The [fixed treatment study](../../livestock/treatment.md) therefore sends
20% of production to direct runoff before treatment. This route accounts
for 88.1% of manure TN export and 93.6% of manure TP export. The first
local measurement to seek is the annual mass leaving the lot relative to
mass produced.

[Run the paired climate and excretion checks](climate/readme.md) to separate
the lot water balance from the nutrient supply. The runs also compare
recovery, incomplete treatment and missing cattle using the same draws.

## Decision check

At fixed collection, receiving-field loss, treatment efficiency and coverage,
a facility program avoids more mass when its untreated direct load times
its removal fraction exceeds the field program's avoided mass. The
[crossover table](crossover.csv) divides field benefit by the facility
removal fraction, then by production to express the tie as a share.

| Nutrient | Field benefit (kg/yr) | Direct load at tie (kg/yr) | Share of production at tie |
|---|---:|---:|---:|
| TN | 10.13 | 15.59 | 1.246% |
| TP | 1.85 | 3.09 | 0.912% |

These are algebraic thresholds for AFO-2 versus AFO-3. Varying direct
release alone leaves the balance of uncollected mass on the lot in this
check. If collection changes, rerun the recovery study because more manure
can reach fields. [Erickson and Klopfenstein (2010)](https://pubmed.ncbi.nlm.nih.gov/20081072/)
reported runoff N below 5% of excreted N for the beef lots they studied.
That upper bound lies above the TN tie and cannot establish which program
would prevail locally. It gives no TP coefficient. The example leaves
costs unspecified.

### Compare those thresholds with measured pen runoff

The [external comparison](pen_comparisons.csv) divides reported mean
pounds in pen runoff by mean pounds excreted per animal over the
same feeding period. Each row applies that ratio to the two synthetic
lots’ fixed annual production in the threshold calculation above.
These are conditional calculations outside the model. Collection, field
loss and facility response stay fixed. Neither source measured the
East Fork facilities or substantiates 99% manure collection.

- **K06** — [Kissinger, Erickson and Klopfenstein, Table 4](https://govdocs.nebraska.gov/epubs/U2300/T001-2006.pdf#page=89).
  Runoff N was measured for 96 summer and 96 winter pens across an
  18-experiment series. The seasonal ratios are 2.75% and 1.49%.
  The latter follows 1.04 / 69.8 and the table’s 1.5% rounded value.
  The paper’s opening summary instead says 1.8%. Keep the underlying
  masses and avoid pooling these data with the potentially overlapping
  2010 review.
- **E00** — [Erickson et al., Table 3](https://govdocs.nebraska.gov/epubs/U2300/T001-2000.pdf#page=67).
  Four calf and yearling trials compared two dietary phosphorus levels.
  Pen runoff P accounts for 1.12–4.72% of calculated excretion. Core
  balances indicate that legacy P and unrecovered mass matter here.
  The reduced ration changes excretion as well as the runoff fraction.

Even the lowest reported ratios exceed the fixed-field ties. At those
ratios, holding current treatment assumptions constant gives a facility
advantage of only 1.98 kg N and 0.42 kg P per year after rounding. This
small margin depends on management and nutrient form. The experiments
measure losses into pen collection basins over feeding periods. They do
not measure annual delivery to streams. The six groups share sites or
experimental designs. They provide no independent field validation or
probability weights. Replacing the PLET factors with these ratios would
confound animal equivalence, manure collection and runoff.

## Reproduce the balance

Use the [treatment commands](../../livestock/treatment.md) with diagnostics.
The [reference balances](../sources.csv) use the R07 treatment study with
one realization per program, zero background and unit delivery. All masses are annual kg
of N or elemental P. Use the names in `report/diagnostics/index.json`
to identify each strategy's files.

1. Read `untreated` in `afo_operation_budgets` using the final TN and TP
   columns. Compare the [operation balance](operation_balance.csv) to
   production from head days × 360/1000 × the [beef excretion factor](../../statistical/deterministic/excretion_factors.csv).
   The control uses TKN as a TN proxy. Direct shortfall is demand minus
   mass available for direct runoff when the supply cap binds.
2. Subtract offsite transfers, handling loss, field application, direct
   runoff and uncollected residual from production. The untreated balance
   error should be zero within 0.000001 kg. For treated lots also subtract
   the direct mass removed. Field export is a subset of applied mass.
3. Sum `final_*_direct_runoff_kg` and `final_*_exported_kg` separately
   across operations. Check both against the corresponding final components
   in `afo_load_components`, then their sum against outlet 1 scenario means
   in `report/decision_report.json`. The [program effects](program_effects.csv)
   use untreated minus scenario. Each avoided fraction uses the untreated
   outlet total as denominator. Parcel 3 receives manure from both operations.
   Summing all placement loads can count a shared parcel twice.

## Records needed for a local estimate

The [record map](record_map.csv) gives a collection schema and destinations
in the [existing inputs](../../data/livestock/readme.md). Keep raw records
private. Key annual records by anonymous operation and year, adding animal
class or receiver as appropriate. For events include event ID, time,
sampling point and constituent. Attach source, method, QA status, uncertainty
and intended use to each record. Reserve separate sites or periods before
estimating inputs. Leave unknowns blank and flag zero denominators.
Only release aggregates reviewed for disclosure risk.

Check upstream inflows, storm coverage and storage changes before comparing
annual masses. [EPA Chapter 7, section 7.7](https://www.epa.gov/sites/default/files/2016-06/documents/chapter_7_may_2016_508.pdf#page=64)
provides a barnyard monitoring example. Retain observed runoff as a check
on the model. Reconcile applied manure with any background field load
before combining sources. Keep [inventory completeness](../../livestock/inventory.md)
separate from treatment coverage. The local leads establish neither active
confinement nor a measured discharge.

## Let collected mass move to fields

[high_collection.gpkg](high_collection.gpkg) sets both synthetic lots'
pre-treatment collection to 99% in `afo_manure_management`. This is an
extreme sensitivity deliberately chosen to cross both treatment rankings.
It has no measured local frequency. Run [the collection case](../cases/collection.yaml) with
`basin-bmp-run` and `basin-bmp-report --diagnostics`. The
operation IDs, animals, hydrology, field assignments, handling fractions
and treatment coefficients stay fixed. Keep the original control intact.

With all remaining supply exported directly, at collection fraction c the
facility benefit per kg produced is `(1 − c) × removal`. The field benefit
is `c × 0.90 × retention × field export fraction × field removal`.
Equating these terms gives collection thresholds of about 98.47% for TN
and 98.87% for TP. Unlike the fixed-field calculation above, this test
moves mass into handling and land application. It is separate from
extra recovery by an installed BMP.

At 99%, facilities avoid 8.13 kg TN and 2.03 kg TP per year. Fields avoid
12.54 kg TN and 2.29 kg TP. Compare each treatment with its own untreated
case. The difference between the 80% and 99% untreated loads is a change
in starting conditions. Crediting that difference to the BMP would
overstate performance.
