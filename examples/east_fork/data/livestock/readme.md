# Livestock treatment inputs

These [three studies](../../livestock/treatment.md) use the statistical
annual model and [mass-based manure accounting](../../../../docs/bundled_models/animal_feeding_operations.md).
The field export fraction acts directly on applied nutrient mass. No
receiving-field runoff adjustment is used.

## Accounting boundary

[parcels.gpkg](parcels.gpkg) retains the original geometries of parcels
1, 2, 3, 4 and 6 from the [statistical control](../../statistical/deterministic/parcels.gpkg).
They cover the two teaching operations, their eligible receivers and one
additional host. There are no downstream links. Outlet 1 sums sources
with unit delivery. All background load rates are zero. This isolates
manure even though a field BMP normally acts on other field sources too.
The model supplies no direct feedlot sediment, so TSS is zero by construction.

[Facility placements](facilities.yaml) use the operation ID, host and
0.05 ha footprint. [Field placements](fields.yaml) use the fixed
`receiving_590` table for parcels 1, 3 and 4. The [combined plan](combined.yaml)
uses both sets. Placement costs are unspecified. No installation uses a
whole host's area to size the facility.

## Fixed cases

The [treatment formulation](formulation_treatment.yaml) reuses the
[two synthetic operations](../../statistical/deterministic/animal_operations.gpkg),
[excretion factors](../../statistical/deterministic/excretion_factors.csv)
and [efficiencies](../../statistical/deterministic/bmp_efficiency.csv).
The groups of 20 and 8 beef cattle occupy their respective lots for 365 days.
The first sends manure to 1 and 3. The second includes its host 3 and the
nearest other eligible field, 4. Parcel 2 receives none.

Of the 80% collected, 10% leaves the study area. Handling retains 75% of
the remaining N and 95% of P. Fields export 5% of applied N and 2% of
applied P. Direct release is limited by the uncollected supply for both
nutrients on both lots. CPS 313 reduces direct TN and TP by 65% and 60%.
CPS 590 reduces surface TN and TP by 30% and 40%. These are teaching values.

The [recovery formulation](formulation_recovery.yaml) changes only the
operation input. [recovery.gpkg](recovery.gpkg) adds
`afo_feedlot_manure_effects` with an additional collection fraction of 0.5.
The model applies that fraction to the uncollected remainder. Separate
inputs for runoff treatment and recovery allow the two effects to be tested.

## Treatment coverage and uncertainty

[coverage.gpkg](coverage.gpkg) adds `AFO_EXTRA` on 6, with its own field
as the explicit receiver. The second original operation keeps its host
and draws zero to two other receivers without replacement from 1, 4 and 6.
Parcel 2 is excluded from the pool because its polygon is only about 4 m².
The assignment can change between draws. Plans remain fixed. An enrolled
field without manure earns zero benefit here.

The [extended facility plan](combined_three_lots.yaml) adds a third CPS 313.
The [full plan](all_sites.yaml) uses `expanded_590` to cover field 6 too.
Only these two plans recognize the extra facility. Its loads are present
even under [no treatment](untreated.yaml).

| Input | Illustrative uncertainty in the [coverage formulation](formulation_coverage.yaml) |
|---|---|
| Average beef head count | 15–25 on host 1 and 6–10 each on 3 and 6. Occupancy stays at 365 days. |
| Production | [Stochastic reference](../../statistical/stochastic/excretion_factors.csv) for beef nitrogen and phosphorus excretion |
| Collection and transfers | 70–90% collected, 0–20% of collected mass exported offsite. Handling retention stays fixed. |
| Surface export from fields | 2.5–7.5% of applied TN and 1–3% of applied TP |
| Recovery | CPS 313 collects 25–75% of the uncollected remainder before failure scaling |
| BMP response | [Stochastic table](../../statistical/stochastic/bmp_efficiency.csv) for 590 and fixed direct rates for 313. Failure retains 25% of efficiency and additional recovery. |

The [evaluation](evaluation_coverage.yaml) draws a shared practice response
profile and failure probability (5–25%) for each parameter set. Animal
inputs, handling, receivers, recovery and failure events can vary by
replicate. The ranges around the teaching values are sensitivity assumptions.
They have no calibration to surveyed operations.

The [missing-herd studies](../../livestock/inventory.md) reuse these
treatment plans and the same scientific seeds. They change the extra
herd's inputs and report its receiving parcel separately.

## Limits of the local inventory

Of 11 candidate livestock records, ten had coordinates inside the modeled
watershed. Three points intersected the 2,563-parcel layer, including one
within a metre of a boundary. Seven fell outside the parcel layer and one
record lacked coordinates. No point intersected the Fivemile crop units.
No candidate was moved to a nearby parcel or used as a modeled facility.

A point on a property cannot establish the location of a confinement area,
operating status, animal numbers, manure destinations or drainage to a
monitoring station. Verify those items before using site-specific inputs.
Pasture or livestock support activity alone provides insufficient evidence
for assigning direct feedlot runoff.
