# How are mixed practices assigned in Fivemile?

The [mixed program](../../fivemile/decisions.md) assigns one candidate
practice per crop unit before enrollment. A unit can receive only that
offer, so [stacking](../../practices/stacks.md) cannot affect the comparison.
[Payments](../../equal_budget/payments.csv) determine how many offers fit.

[offers.gpkg](offers.gpkg) copies 309 geometries, an empty `parcel_down`
table and two sets of selection weights from [parcels.gpkg](../../equal_budget/parcels.gpkg).
It controls enrollment only. The [annual model](../../equal_budget/formulation.yaml)
uses all 309 original units in every baseline.

| Eligibility table | No-till (329) | Cover crops (340) | Nutrient management (590) | Total |
|---|---:|---:|---:|---:|
| `offer_mix` | 103 | 103 | 103 | 309 |
| `offer_prior_1` | 35 | 93 | 103 | 231 |
| `offer_prior_2` | 43 | 96 | 103 | 242 |

1. For `offer_mix`, sort the field IDs by ascending SHA-256 digest of
   the UTF-8 text `fivemile-v1/{pid}`, substituting the unpadded decimal ID.
   Cycle through 329, 340 and 590 in that order. This gives a reproducible
   example with equal numbers of offers. Enrolled counts, acres and dollars
   can differ by practice.
2. For each [prior-use scenario](../../equal_budget/enrollment.md#prior-use),
   drop the offer if `prior_<cps>_<scenario>` in [prior_use.csv](../../equal_budget/prior_use.csv)
   is 1. Keep every 590 offer because no prior-use proxy is available.
   Leave excluded fields without a replacement offer.
3. Run both inventories for each scenario. Exclusions change the queue
   and where the budget goes. The differences reflect both effects.

These assignments test sensitivity. Farm participation and prior practices
remain unknown.
