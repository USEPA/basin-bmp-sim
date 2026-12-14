# Which practice changed on the field?

The comparison starts with a management change on the **same land**. A field
already in no-till earns no new conversion credit. A winter cover already in
the rotation belongs in the baseline. Where the history is unknown, show the
consequences of assuming a change and of giving no additional credit. The
[source guide](../evidence/source_guide.csv) identifies each study below.

## No-till and phosphorus in surface runoff

[Shipitalo et al. (2013)](https://doi.org/10.2136/sssaj2013.01.0045)
(S34, abstract and Table 3) monitored two chisel-tilled and two no-till
watersheds near Coshocton, Ohio, over 16 crop years. All four shared a
corn–soybean rotation with contour farming and rye after soybean.
The two groups differed in soils and runoff. Their annual means describe
a management comparison across sites, with limited replication.

| Surface export, kg P/ha/yr | Chisel | No-till | Chisel minus no-till |
|---|---:|---:|---:|
| Dissolved P | 0.21 | 0.32 | −0.11 |
| Remaining P by subtraction | 0.63 | 0.47 | +0.16 |
| Total P | 0.84 | 0.79 | +0.05 |

The increase in dissolved P offsets much of the decrease in other P.
Only the total belongs in a TP balance. These numbers use the paper's
reported means. Averaging the [rounded crop records](../sources/coshocton_surface.csv)
(S33) gives 0.85 and 0.80 kg TP/ha/yr. Keep each calculation internally
consistent. The paper's nitrate-N and soil losses also differ by tillage,
but neither supplies a measured total nitrogen (TN) or suspended solids response.

How sensitive is the sign to the initial P mix? Assume just for this check
that each component retains its observed no-till to chisel ratio. If
`d` is the dissolved fraction of **surface TP before treatment**, the
avoided fraction is `d × (1 − 0.32/0.21) + (1 − d) × (1 − 0.47/0.63)`.
It is 5.95% at the study's 25% dissolved share and crosses zero at 32.65%.
The threshold depends on the transferred ratios. It says nothing about
the fraction of land drained by tile or the fraction of TP in tile flow.

[Daryanto et al. (2017)](https://doi.org/10.2134/jeq2017.03.0121)
(S20) also found opposing responses by P form, with effects varying by
slope, weather and management. For CPS 329, check previous tillage,
operations, duration, residue, slope and fertilizer placement. The
[PLET comparison](../plet_rusle/deterministic/bmp_efficiency.csv) defines
a specific conservation tillage class with at least 60% residue. A no-till
label alone cannot demonstrate that a field matches that class.

## Cereal rye, fertilizer management and nitrate in tile drainage

An Ohio example for CPS 340 is cereal rye after corn ahead of soybean.
The [Midwest Cover Crops Council's Ohio guide](https://midwestcovercrops.org/wp-content/uploads/2020/01/MCCC-116-OH-post-corn.pdf)
(S53, pp. 1–2) suggests drilling 40–60 lb of pure live seed per acre soon
after harvest, ideally before November 15 in southern Ohio. Its introductory
termination window starts when actively growing rye reaches 6–12 inches
or about two weeks before soybean planting, whichever comes first.
Verify field operations and the applicable Ohio standard (S16). This
example defines a candidate treatment. It gives no pollutant credit by itself.

[Gentry et al. (2024)](https://doi.org/10.1002/jeq2.20530) (S50, Table 1)
compared fertilizer programs on a tile-drained farm in Douglas County,
Illinois, in 2016–2019. Both phases of the rotation were present each year.
Only corn received fertilizer N. The full rate was 179 kg N/ha through
2018 and 202 in 2019. These are annual **tile nitrate-N** loads in kg N/ha.

| Corn fertilizer program | Corn | Soybean | Equal phase mean |
|---|---:|---:|---:|
| Full fall (100F) | 38.9 | 18.9 | 28.90 |
| Full spring (100S) | 26.1 | 16.6 | 21.35 |
| Reduced spring (75S) | 23.1 | 13.5 | 18.30 |
| Half spring, half side-dress | 23.2 | 15.5 | 19.35 |
| Same split plus cover | 21.5 | 10.9 | 16.20 |

Three details change the interpretation.

- **When rye grew.** Cereal rye following corn survived each winter.
  Planting method varied and termination ranged from about a month to
  one day before soybean planting. Other covers attempted before corn
  failed or produced negligible growth. Under the same split program,
  soybean-phase losses fell by 4.6 kg N/ha/yr (29.7%). The soybean
  difference was significant, while the corn difference and the cumulative
  rye increment over the split program were not (S50 §§2.3, 3.3–3.5).
  These means already reflect establishment conditions.
- **Which operation changed.** Moving from full fall to spring plus
  side-dress changed fertilizer form and inhibitor use as well as timing.
  The spring-only rate comparison isolates a 25% rate cut. The study
  found no significant cumulative nitrate reduction for that cut and
  measured lower corn yield, 11.5 versus 12.5 Mg/ha (S50 Figure 2 and
  Table 2). Check yield effects before valuing fertilizer savings.
- **What can be added.** For equal crop areas the fall-to-split change
  avoids 9.55 kg N/ha/yr and the subsequent cover increment 3.15, for
  12.70 total. The published 43% refers to cumulative loss for the whole
  package. Computing a ratio from rounded annual phase means gives
  43.9%. Neither figure isolates rye. To estimate a TN change from a
  tile nitrate fraction, apply it only to the baseline nitrate-N mass
  entering that pathway and state what happens to the remaining TN.

## Does rye add the same benefit to every field?

[Rogovska et al. (2025)](https://doi.org/10.1002/jeq2.20668) (S51) measured
15.5 kg nitrate-N/ha/yr in drainage with fall chisel tillage and 5.8 with
no-till plus winter rye. The 9.7 difference combines two changes.
[Waring et al. (2020)](https://doi.org/10.1002/jeq2.20056) (S52) compared
rye under both tillage regimes in Iowa. Rye reduced tile nitrate loss under
chisel tillage. On no-till plots the study detected no further reduction.
Test a case with no additional benefit where a joint response is uncertain.

[Hanrahan et al. (2021)](https://doi.org/10.1016/j.jenvman.2021.112910)
(S19) found lower annual tile TN and higher annual tile TP in the cover
crop group across 40 north-central Ohio fields. Monthly average tile TP
did not differ significantly. Keep an adverse tile P case possible without
inferring an annual rye coefficient from a monthly difference. PLET
omits subsurface treatment and restricts the selected cover crop TP and
sediment effects to high tillage (S18). Applying those effects unchanged
after a switch to no-till would violate that condition.
