# Singapore Airlines cargo route review

I compared how much freight Singapore Airlines (SQ) carried per flight with other airlines flying the same US routes. Of the 14 airport pairs SQ served between January 2024 and June 2026, four had at least one other airline with a similar service and enough flights to compare.

**JFK–Frankfurt was the only route where SQ fell at least 5% behind for three consecutive months.** The gap lasted from January through June 2026. SQ's own average fell 3.9% from the first half of 2025, while the other airlines' combined average rose 75.5%.

## Results

The weights below are US short tons per flight. Each year covers January to June. I pooled the other airlines' freight and divided by their total flights, so a daily service counts more than a weekly one.

| Airport pair | SQ 2025 | Others 2025 | SQ 2026 | Others 2026 | SQ gap in 2026 |
|---|---:|---:|---:|---:|---:|
| JFK–Frankfurt | 9.3 | 8.9 | 9.0 | 15.6 | −42.6% |
| Anchorage–Hong Kong | 97.1 | 87.6 | 93.5 | 93.6 | −0.1% |
| Los Angeles–Narita | 14.9 | 15.2 | 15.7 | 14.1 | +11.6% |
| San Francisco–Singapore | 6.9 | 4.5 | 10.4 | 3.7 | +179.3% |

![January to June freight per flight for SQ and other airlines in 2025 and 2026, with a separate scale for freighters](reports/charts/summary.png)

## Monthly comparisons

Each point shows one month's freight divided by that month's flights. The table above uses the totals for January through June of each year. SQ has no records for November 2025, so I left that month blank for every airline.

The [US DOT reports](https://www.transportation.gov/policy/aviation-policy/us-international-air-passenger-and-freight-statistics-report) combine both directions and all aircraft on each route. I checked the [T-100 segment data](https://transtats.bts.gov/DL_SelectFields.aspx?QO_fu146_anzr=&gnoyr_VQ=FJE) to see how much that mattered.

### New York JFK and Frankfurt

Lufthansa operated one freighter flight on this route in the first half of 2025 and 98 a year later. Of those 98 flights, 88 came between April and June 2026, when the gap was widest.

Comparing the two first halves, SQ's average from Frankfurt to JFK fell on both passenger flights (2.35 to 1.22 short tons) and freighters (20.75 to 20.32). From JFK to Frankfurt, SQ flew only passenger aircraft and the average rose from 4.44 to 5.36. I'd ask the Frankfurt sales team whether SQ lost bookings to Lufthansa from April onwards.

![JFK-FRA monthly freight per flight. The other airlines pulled further ahead of SQ in April 2026.](reports/charts/jfk-fra.png)

### Anchorage and Hong Kong

In the first half of 2026, SQ averaged 93.5 short tons per flight and the other airlines averaged 93.6. Only the other airlines flew the lighter return leg. All 108 SQ flights went from Hong Kong to Anchorage.

The six freighter operators in the [same-direction comparison](reports/method.md#what-changes-when-flights-are-separated) averaged 118.9 short tons from Hong Kong and just 47.9 on the way back. On flights from Hong Kong, SQ trailed them by 21.4%.

The peak at 169.8 short tons per flight spans November and December 2024. SQ reported exactly 2,887 short tons on 17 flights in each month. Even the weights in pounds match, so I'd check for a repeated report before treating this as a seasonal peak.

![ANC-HKG monthly freight per flight. SQ and the other airlines averaged about 94 short tons in the first half of 2026.](reports/charts/anc-hkg.png)

### Los Angeles and Tokyo Narita

SQ's average dropped from 15.0 short tons per flight in October 2024 to 7.8 in November, then recovered to 13.8 in December. Freight per flight fell in both directions while the other airlines' average rose. I'd check November's figures against the flight manifests and ask whether planners changed how much space they reserved for cargo.

SQ led from February through June 2026. Its biggest lead came in May, at 17.6 short tons per flight against 12.3 for the other airlines.

![LAX-NRT monthly freight per flight for SQ and the other airlines](reports/charts/lax-nrt.png)

### San Francisco and Singapore

The dashed line is United, the only qualifying rival. SQ trailed United from March through May 2025, then jumped to 15.7 short tons per flight in June. In 2026, SQ led in all six months. Its June average was lower at 12.4, but it carried over 10 short tons per flight every month from February through June. That lifted SQ's first-half average from 6.9 to 10.4.

![SFO-SIN monthly freight per flight for SQ and United](reports/charts/sfo-sin.png)

## SQ across all 14 routes

I grouped routes by average seats and freight per flight. A route in the passenger group can still include freighter flights. In November 2024, freight per flight fell on eight of the nine routes in the passenger group. On [four freighter routes](reports/method.md#exceptions-kept-visible), including Anchorage–Hong Kong, SQ reported exactly the same flight counts and freight weights in November as in December.

![Monthly freight per flight across SQ routes, split into passenger and freighter groups](reports/charts/sq-service.png)

The [method and data checks](reports/method.md) explain which airlines qualified, how I handled missing months and how I verified the units. The public data cannot tell us how much space was available for sale or which shipments were profitable.

## Run locally

I used Python 3.12, Java 21, Make and curl. Set `JAVA_HOME` to the JDK directory and run these commands from the project root.

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
make all
make test
```

`make all` downloads seven files into `data/raw/`, runs PySpark locally and writes the tables to `reports/tables/` and plots to `reports/charts/`. The repository includes the six charts above and [the list of airlines considered for each route](reports/tables/eligibility.csv). The raw data, other tables and a separate seat occupancy chart stay local.

- `make run` repeats the analysis using the downloaded files.
- `make charts` redraws the plots from the CSVs without starting Spark.
- `make test` runs the Spark tests with small examples. The report checks run once the tables exist.

The analysis ends in June 2026. The pipeline checks row counts and control totals against that snapshot. See [download options](reports/method.md#download-options) if the T-100 form changes or you only need the four DOT tables.

## Why PySpark?

The 875,369 input rows fit in pandas. I used Spark to practise checking join keys, ranking airlines within routes and comparing months across years. With flight-level data, I would partition by month, store the data in Parquet and reprocess only the months affected by revisions.
