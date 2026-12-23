# What if the largest sediment loads miss treatment?

A simple average of contact fractions can conceal which installations receive
the most mass. Suppose two routes carry 90 and 10 kg/yr within their designs.
At 40% removal of contacting sediment, full contact on the smaller route
alone removes 4 kg/yr. Switching full contact to the larger route removes
36 kg/yr. Both assignments average 50% contact across installations.

## Controlled Fivemile comparison

The [published map](../../science/load_contact/readme.md) gives **16.61%
to 83.39% mass-weighted contact** at 50% mean site contact. For new maps,
run the [two-stage workflow](../../research/workflows.md). Complete the
independent studies, prepare ranked inputs from their retained masses,
run `ranked.csv`, then collect both sets.

The [experiment](../../tools/contact.py) selects positions 149–160 of 309
units ranked by area then parent ID before drawing loads. This limits
size variation. Each hypothetical [waterway](readme.md#surface-sediment-and-a-grassed-waterway)
receives one quarter of local surface sediment and removes 40% of
contacting mass without failures. Expected loading is 250 kg/ha/yr.
Sum the 12 rows of `load_contact/installation.csv` once for the
[installed cost](../../practices/structural_costs.md). All cases reuse the
same installations. Keep the overlapping single-site exercise separate.

On each map, assign 12 equally spaced contact fractions from zero to one
once each. This gives a mean of 0.50 across sites in every case.

| Case | Assignment |
|---|---|
| `independent` | Shuffle the fractions using a separate keyed random stream with no load information. |
| `high_bypass` | Give the largest design masses the least contact. |
| `low_bypass` | Give the largest design masses the most contact. |

Sort pretreatment design masses from the independent study by mass then
parent ID. Rerun the same map with each ranked assignment. With equal,
positive conditional efficiency these orders bound removal. Neither has
an assigned probability. One shuffle can differ substantially from the
mean across all permutations.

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
