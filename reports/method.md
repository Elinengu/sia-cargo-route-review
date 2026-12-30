# How to reproduce the route decisions

[Back to the results](../README.md)

The [airline selection table](tables/eligibility.csv) is included here. Run `make all` to reproduce it and generate the other tables in `reports/tables/`.

## From 875,369 records to 289,055 departure keys

The [DOT international reports](https://www.transportation.gov/policy/aviation-policy/us-international-air-passenger-and-freight-statistics-report) cover nonstop segments between US and foreign airports. Each row represents a month for an operating carrier on an airport pair, with both directions combined. The US airport comes first regardless of direction. Connecting freight can count on the segment, so these flows do not measure local demand. Freight excludes mail.

I read all 90 months from January 2019 to June 2026 and used `year, month, carrier, usg_apt, fg_apt` as the key. I checked that scheduled plus charter equals the reported total. I compared all 16 original fields before dropping exact seat copies, then checked key uniqueness in each table. Conflicting records stop the job.

| DOT table | Input rows | Exact copies removed | Keys without a departure | Departure keys with a match | Departure keys without a match |
|---|---:|---:|---:|---:|---:|
| [Departures](https://data.transportation.gov/d/innc-gbgc) | 289,055 | 0 | 0 | 289,055 | 0 |
| [Freight](https://data.transportation.gov/d/u4sg-r5vg) | 141,396 | 0 | 0 | 141,396 | 147,659 |
| [Seats](https://data.transportation.gov/d/bpdu-tujd) | 226,608 | 18 | 5 | 226,585 | 62,470 |
| [Passengers](https://data.transportation.gov/d/xgub-n9bw) | 218,310 | 0 | 0 | 218,310 | 70,745 |

I left-joined each table to departures. The five unmatched seat records belong to XP in January 2020 and OH in August 2020. None has a flight count for the same key. `audit.json` lists all five. The joins kept every departure key exactly once.

When a flight count exists, I treat absent freight as zero carried and absent seats as zero offered. These are assumptions. Missing passenger counts stay unknown. A missing departure record produces no observation. Monthly seat occupancy is passengers divided by seats, with no ratio when seats are zero. For example, United on SFO–SIN reached 84.0% in June 2026. This is a separate passenger planning example.

## What qualifies for comparison

* **Period.** I kept January 2024 through June 2026 to focus on recent service patterns and leave pandemic disruptions outside the comparison. SQ has no November 2025 departures in this snapshot, so I excluded it for every airline. That leaves 29 months. The annual comparisons use only January to June in each year.
* **Reporting break.** Nippon Cargo Airlines (KZ) reported 15,448 short tons on 155 flights in March 2022 and 14 on 164 flights in April. The source does not explain why. I excluded KZ from April 2022 onwards and left its reported values unchanged in the audit.
* **Service group.** I divided total seats and total freight by total flights for each airline and airport pair over the full 29 months. At least 60 seats per flight puts a carrier in the passenger group. Below 20 seats and at least five short tons per flight puts it in the freighter group. I excluded the 20 to under 60 band and low-seat services below five tons. This reduces comparisons with small charters.
* **Rivals.** A rival must fly the same airport pair in the same service group at least 30 times across those 29 months. That screens out occasional flights without requiring daily service. It does not guarantee a stable monthly average. [`eligibility.csv`](tables/eligibility.csv) shows the decisions for every candidate after the KZ exclusion. Ten SQ pairs had no eligible rival. Of the four remaining pairs, one carrier (UA) appears on two, giving 17 rival-route combinations and 16 distinct rivals.
* **Gap.** For the route and period, divide each side's total freight by its total departures. The rival side pools all eligible operators' flights. The reported percentage is `100 × (SQ per flight / rival per flight − 1)`. A zero or missing rival average leaves the gap blank. The first-half results use unrounded totals, with six observed months on each side. Monthly ranks and year-on-year changes are in `carrier_months.csv`. A calendar window looks back exactly 12 months, so a missing month cannot shift the comparison.
* **Review.** I required a deficit of at least 5% for three consecutive calendar months. A single weak month can reflect frequency or cargo mix. The latest 12 observed months run from June 2025 through June 2026, skipping November 2025. Any missing month breaks a run. This rule sets a review priority, without implying statistical significance.

## Cross-checking the weight unit

The summary CSV does not identify the kind of ton. [BTS TranStats](https://transtats.bts.gov/DL_SelectFields.aspx?QO_fu146_anzr=&gnoyr_VQ=FJE) reports freight and payload in pounds. One US short ton is [2,000 pounds](https://www.nist.gov/document/2025-nist-handbook-133-appendix-e#page=29). I combined T-100 directions and configurations by month and divided freight pounds by 2,000. **All 356 SQ route-months** agreed to within half a short ton and had the same number of flights. This is an empirical unit check against a second publication of the underlying reports. See `sq_units.csv` for each month and route.

| SQ control, January–June 2026 | Flights | DOT short tons | T-100 pounds | Pounds divided by 2,000 |
|---|---:|---:|---:|---:|
| Anchorage–Hong Kong | 108 | 10,100 | 20,199,509 | 10,099.75 |
| All US routes | 3,642 | 45,447 | 90,892,111 | 45,446.06 |

DOT totals add whole monthly values. Converting the combined pounds once gives a slightly different total.

## What changes when flights are separated

[BTS configuration codes](https://www.bts.gov/sites/bts.dot.gov/files/docs/explore-topics-and-geography/topics/airlines-and-airports/230176/reference-file-db28-segment-data-product.pdf#page=7) distinguish passenger aircraft (1) from cargo aircraft (2). I kept mixed services in the main screen. The additional comparisons start with the same eligible carriers and require SQ and each rival to fly at least 30 times **in each first half** in the same configuration. I applied the threshold separately to each direction in `fixed_direction.csv` and pooled directions in `fixed_comparison.csv`. Both weight carriers by their actual flights, so market shares and aircraft models can still differ.

**Frankfurt.** Lufthansa operated 88 of its 98 first-half 2026 freighter flights between April and June (`jfk_mix.csv`). SQ had 179 freighter departures, all from Frankfurt, and 358 passenger departures across the two directions. Condor (DE), a lower-freight rival in 2025, has no first-half 2026 flights here. Removing freighters and holding the passenger rival set to DL and LH changes the story. SQ's passenger average slipped from 3.40 to 3.29 while those two rivals rose from 9.69 to 10.09. There is no qualifying same-configuration cargo comparison for this pair within the original roster.

**Hong Kong.** The six operators that qualified on HKG–ANC averaged 118.9 short tons on 1,780 freighter flights from Hong Kong and 47.9 on 959 flights in the opposite direction in the first half of 2026. Pooling those flights gives 94.1. The 93.6 in the main table uses all eligible flights in the DOT summary, including less frequent services. SQ flew only from Hong Kong on this pair.

For SQ freighters on HKG–ANC, freight divided by reported payload fell from 82.3% to 77.3%. I calculate this weight share only for cargo configuration 2. Total passenger-aircraft payload also serves passengers and bags. Even on freighters the ratio cannot show usable volume, weight limits on a particular day or space already committed to through shipments. See `direction.csv` for the payload totals.

## Exceptions kept visible

* **November and December 2024.** SQ reported the same flights and freight in both months on ANC–HKG, DFW–BRU, LAX–AMS and LAX–BRU. On ANC–HKG both report 2,887 short tons over 17 flights, or 169.8 per flight. T-100 repeats 5,773,594 pounds each month. I kept both observations because they have different dates. Neither month enters the January–June averages or the review window.
* **November 2024 on LAX–NRT.** From October to November, SQ freight per flight fell from 10.1 to 5.5 short tons from Los Angeles and from 19.9 to 10.1 from Narita. T-100 shows the same aircraft type and 264 seats per flight in both months. The reports alone cannot tell us whether the figures were incomplete or whether SQ changed its cargo allocation.
* **May 2024 on SFO–SIN.** Four short tons over 62 flights agrees with 7,868 pounds in T-100. I kept it without inferring a demand collapse. Excluding May would lift the first-half 2024 average from 5.45 to 6.56. It does not affect the 2025–26 comparison.
* **Other carriers.** Eleven rival records fail the half-ton or departure check. I listed them in `rival_differences.csv`. Seven differ by less than one ton. T-100 includes three extra months (DE on JFK–FRA in June 2024 and June 2025, JL on LAX–NRT in July 2025). In February 2025, CX on ANC–HKG has 428 flights in the summary and 213 in T-100. I kept the publications separate and did not overwrite the primary figures.

## Download options

`python -m cargo.fetch` retrieves the original four DOT views and posts the field selection to the public [T-100 International Segment form](https://www.transtats.bts.gov/DL_SelectFields.aspx?gnoyr_VQ=FJE&QO_fu146_anzr=Nv4%20Pn44vr45). The downloader retries interrupted transfers. It reuses local files unless you pass `--refresh`.

If the form changes, choose all geographies and all months for 2024, 2025 and 2026 separately. Select the fields listed in [cargo/fetch.py](../cargo/fetch.py) under `FIELDS`. Save the zip files as `data/raw/t100_2024.zip`, `t100_2025.zip` and `t100_2026.zip`. Each contains `T_T100I_SEGMENT_ALL_CARRIER.csv`. The pipeline ignores months after June 2026.

For the route screen alone, run `python -m cargo.fetch --summary-only` followed by `python -m cargo --summary-only` in the activated virtual environment. This skips the T-100 checks. Use the full build before running the report tests.
