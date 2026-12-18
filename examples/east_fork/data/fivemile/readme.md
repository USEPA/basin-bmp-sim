# How are mixed practices assigned in Fivemile?

The [program comparison](../../fivemile/decisions.md) holds one candidate
practice per field fixed while the framework draws fields and applies
[public payments](../../equal_budget/payments.csv). A field can receive
at most one practice. This keeps [stacking effects](../../practices/stacks.md)
out of the comparison.

[offers.gpkg](offers.gpkg) contains enrollment inputs only. The 309 crop
geometries, empty `parcel_down` table and two sets of selection weights
come from [parcels.gpkg](../../equal_budget/parcels.gpkg). The annual
[formulation](../../equal_budget/formulation.yaml) continues to use the
original parcels for every program.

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
   Leave excluded fields without a replacement offer. All fields still
   contribute to the same baseline.
3. Run both inventory draws for each fixed scenario. Drawing from a smaller
   pool changes which fields come next. The resulting contrast includes
   both prior-use exclusions and reallocation of the budget.

The assignment is illustrative and the prior-use scenarios are proxies.
The comparison measures sensitivity to these assumptions. It cannot
establish actual participation or previous management on individual farms.
