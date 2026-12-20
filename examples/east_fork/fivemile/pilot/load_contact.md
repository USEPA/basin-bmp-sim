# What if the largest sediment loads miss treatment?

A simple average of contact fractions can conceal which installations receive
the most mass. Suppose two routes carry 90 and 10 kg/yr within their designs.
At 40% removal of contacting sediment, full contact on the smaller route
alone removes 4 kg/yr. Switching full contact to the larger route removes
36 kg/yr. Both assignments average 50% contact across installations.

## Controlled Fivemile comparison

Run the [published three-case comparison](../../science/load_contact/readme.md)
for its original map. For new maps, follow the [two-stage workflow](../../research/workflows.md).
Run the independent studies first, prepare the ranked inputs from their
retained masses, run all studies in `ranked.csv`, then collect both sets.
The [experiment](../../tools/contact.py) selects 12 crop
units around the median area before sampling sediment loads. Sorting by
area and then parent ID gives positions 149–160 among 309 candidates. Using
a compact span of area ranks limits the influence of field size. These are
hypothetical installations. Field suitability and flow paths are unknown.

Each unit receives one local grassed waterway (CPS 412). The study reuses
the [single-waterway design and conditional efficiency](readme.md#surface-sediment-and-a-grassed-waterway).
One quarter of the unit's surface TSS enters the design. The assumed
efficiency is 40% of contacting sediment, with no placement failures. Load
rates follow the pilot's stochastic curve with an expected 250 kg/ha/yr.
All cases use the same saved installations and prices. The collector
records one row per site in `load_contact/installation.csv` using the
[installed area prices](../../practices/structural_costs.md).
Sum these 12 rows once for the inventory cost. The same host can also appear in the single-site
experiment, so keep the two experiments separate.

On each map, assign 12 equally spaced contact fractions from zero to one
once each. This gives a mean of 0.50 across sites in every case.

| Case | Assignment |
|---|---|
| `independent` | Shuffle the fractions using a separate keyed random stream with no load information. |
| `high_bypass` | Give the largest design masses the least contact. |
| `low_bypass` | Give the largest design masses the most contact. |

The first study supplies the annual evaluator's pretreatment masses.
The next two studies sort those masses with parent ID breaking ties,
then rerun the same map with site-specific contact rules. The orderings
bound removal over permutations of these fractions when conditional
efficiency is constant and positive. They are sensitivity limits.
The experiment assigns no probability to either limit. One shuffle per
map can differ substantially from the expectation over all shuffles.

## Reading and replaying the results

Within the new experiment's `load_contact/` directory, `load_contact.csv` reports
one row per map and case. The column `fraction` divides total exposed
mass by total design mass, leaving the ratio undefined at zero design
mass. The column `mean_contact` gives equal weight to each installation.
In `load_contact_routes.csv`, `fraction` refers to a single route. Use
`landscape_id`, `case` and `source_pid` to inspect paired routes.
For each route, design mass equals exposed plus bypassed mass. Residual
mass includes bypass and mass outside the design. The study checks
total removal against the change at the crop source.

Each map and case has an independent study definition. To replay the
first map with high bypass, run the following from that output directory
with the package installed and a new destination.

```bash
basin-bmp-run inputs/study_high_bypass_1.yaml replay_high_bypass_1
```

These local examples leave bypassed sediment on the original pathway.
They do not resolve storm hydraulics, model upstream contributions,
or establish how much sediment reaches a downstream outlet.
