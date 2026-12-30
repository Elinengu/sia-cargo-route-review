"""Build the departure panel and screen SQ airport pairs in PySpark."""

from functools import reduce
from operator import or_

from pyspark.sql import Window
from pyspark.sql import functions as F

from .fetch import RAW, TABLES

KEY = ["year", "month", "carrier", "usg_apt", "fg_apt"]
HEADER = (
    "data_dte year month usg_apt_id usg_apt usg_wac fg_apt_id fg_apt fg_wac "
    "airlineid carrier carriergroup type scheduled charter total"
).split()
MIN_FLIGHTS = 30
MISSING = 202511
END = 202606


def require(condition, message):
    if not condition:
        raise ValueError(message)


def clean_table(raw, name):
    # Remove copies only when every original field agrees. Conflicts must stop the build.
    clean = raw.distinct() if name == "seats" else raw
    invalid = reduce(or_, (F.col(k).isNull() for k in KEY + ["total", "scheduled", "charter", "type"]))
    invalid |= (
        (F.lower("type") != name)
        | ~F.col("month").cast("int").between(1, 12)
        | (F.col("total").cast("long") < 1)
        | (
            F.col("total").cast("long")
            != F.col("scheduled").cast("long") + F.col("charter").cast("long")
        )
    )
    data = clean.select(*KEY, F.col("total").cast("long").alias(name), invalid.alias("invalid"))
    data = data.withColumns({"year": F.col("year").cast("int"), "month": F.col("month").cast("int")})
    checks = data.agg(
        F.count("*").alias("rows"),
        F.countDistinct(*KEY).alias("keys"),
        F.count_if("invalid").alias("bad"),
        F.countDistinct("year", "month").alias("months"),
    ).first()
    require(checks.bad == 0, f"{name}: invalid key, month or total")
    require(checks.rows == checks.keys, f"{name}: duplicate keys after cleaning")
    return data.drop("invalid"), checks


def load_panel(spark):
    tables, audit = {}, {}
    for name, (code, expected) in TABLES.items():
        raw = spark.read.csv(str(RAW / f"us_{code}.csv"), header=True, mode="FAILFAST")
        require(raw.columns == HEADER, f"{name}: unexpected columns")
        # Retain the original string fields until exact copies have been identified.
        period = F.col("year").cast("int") * 100 + F.col("month").cast("int")
        raw = raw.filter(period.between(201901, END)).cache()
        count = raw.count()
        require(count == expected, f"{name}: expected {expected} rows, got {count}")
        table, checks = clean_table(raw, name)
        copies = count - checks.rows
        require(copies == (18 if name == "seats" else 0), f"{name}: unexpected copies")
        require(checks.months == 90, f"{name}: missing months in snapshot")
        tables[name] = table.cache()
        tables[name].count()
        raw.unpersist()
        audit[name] = dict(input=count, exact_copies=copies, keys=checks.keys)

    base = tables["departures"]
    panel = base
    orphans = {}
    for name in ("freight", "seats", "passengers"):
        unmatched = tables[name].join(base, KEY, "left_anti").orderBy(*KEY).limit(6).collect()
        require(len(unmatched) == (5 if name == "seats" else 0), f"{name}: orphan count changed")
        orphans[name] = [r.asDict() for r in unmatched]
        matched = audit[name]["keys"] - len(unmatched)
        audit[name].update(
            without_departures=len(unmatched),
            matched=matched,
            missing_on_departures=audit["departures"]["keys"] - matched,
        )
        panel = panel.join(tables[name], KEY, "left")

    panel = (
        panel.withColumn("period", F.col("year") * 100 + F.col("month"))
        .withColumn("route", F.concat_ws("-", "usg_apt", "fg_apt"))
        .fillna(0, subset=["freight", "seats"])
        .cache()
    )
    n = panel.count()
    require(n == 289055, f"Left joins changed the departure count to {n}")
    for table in tables.values():
        table.unpersist()
    sq = panel.filter("carrier = 'SQ' AND period BETWEEN 202601 AND 202606")
    anc = sq.filter("route = 'ANC-HKG'").agg(F.sum("freight"), F.sum("departures")).first()
    totals = sq.agg(F.sum("freight"), F.sum("departures")).first()
    require((anc[0], anc[1], totals[0]) == (10100, 108, 45447), "SQ H1 2026 control totals failed")
    require(
        not panel.filter("carrier = 'SQ' AND period = 202511").take(1), "Revisit November 2025 exclusion"
    )
    return panel, dict(
        tables=audit,
        joined=n,
        orphans=orphans,
        sq_h1_2026=dict(
            freight=totals[0], flights=totals[1], anc_hkg_freight=anc[0], anc_hkg_flights=anc[1]
        ),
    )


def exclude_kz(data):
    return data.filter("carrier != 'KZ' OR period < 202204")


def profile(data):
    # Ratios of sums give each flight equal weight even when schedules differ by month.
    grouped = data.groupBy("route", "carrier").agg(
        F.sum("departures").alias("flights"),
        F.sum("freight").alias("tons"),
        F.sum("seats").alias("seats"),
    )
    return (
        grouped.withColumn("seats_per_flight", F.expr("seats / flights"))
        .withColumn("tons_per_flight", F.expr("tons / flights"))
        .withColumn(
            "service",
            F.when(F.expr("seats >= 60 * flights"), "passenger")
            .when(F.expr("seats >= 20 * flights"), "unclear")
            .when(F.expr("tons >= 5 * flights"), "freighter")
            .otherwise("low cargo"),
        )
    )


def candidates(data):
    carriers = profile(data)
    subject = carriers.filter("carrier = 'SQ'").select("route", F.col("service").alias("sq_service"))
    return carriers.join(subject, "route").withColumn(
        "status",
        F.when(F.col("carrier") == "SQ", "subject")
        .when(~F.col("service").isin("passenger", "freighter"), "unclassified")
        .when(F.col("service") != F.col("sq_service"), "different service")
        .when(F.col("flights") < MIN_FLIGHTS, "too few flights")
        .otherwise("rival"),
    )


def monthly_carriers(data, choices):
    eligible = choices.filter("status IN ('subject','rival')").select("route", "carrier", "service")
    by_route = Window.partitionBy("route", "period", "service").orderBy(F.desc("tons_per_flight"))
    same_month = Window.partitionBy("route", "carrier").orderBy("month_index").rangeBetween(-12, -12)
    return (
        data.join(eligible, ["route", "carrier"])
        .select(
            "route",
            "carrier",
            "service",
            "year",
            "month",
            "period",
            "departures",
            "freight",
            "seats",
            "passengers",
        )
        .withColumn("month_index", F.expr("year * 12 + month"))
        .withColumn("tons_per_flight", F.expr("freight / departures"))
        .withColumn("seats_per_flight", F.expr("seats / departures"))
        .withColumn("passenger_load_pct", F.expr("100 * try_divide(passengers, seats)"))
        .withColumn("rank", F.dense_rank().over(by_route))
        .withColumn("prior_year_tpf", F.max("tons_per_flight").over(same_month))
        .withColumn("yoy_pct", F.expr("100 * (try_divide(tons_per_flight, prior_year_tpf) - 1)"))
    )


def compare(carriers, by):
    """Pool rival flights first. A missing or zero rival denominator has no percentage gap."""
    keys = ["route", "service", *by]

    def totals(data, prefix):
        return data.groupBy(*keys).agg(
            F.sum("freight").alias(prefix + "_tons"),
            F.sum("departures").alias(prefix + "_flights"),
            F.countDistinct("period").alias(prefix + "_months"),
        )

    sq = totals(carriers.filter("carrier = 'SQ'"), "sq")
    others = totals(carriers.filter("carrier != 'SQ'"), "rival")
    return (
        sq.join(others, keys, "left")
        .withColumn("sq_tpf", F.expr("sq_tons / sq_flights"))
        .withColumn("rival_tpf", F.expr("rival_tons / rival_flights"))
        .withColumn("gap_pct", F.expr("100 * (try_divide(sq_tpf, rival_tpf) - 1)"))
    )


def streaks(monthly):
    # Only the last 12 observed SQ months qualify. Integer calendar indices preserve gaps.
    recent = monthly.select("period").distinct().orderBy(F.desc("period")).limit(12)
    below = monthly.join(recent, "period").filter(
        "rival_tons > 0 AND 100 * sq_tons * rival_flights <= 95 * rival_tons * sq_flights"
    )
    order = Window.partitionBy("route").orderBy("month_index")
    runs = (
        below.withColumn("block", F.col("month_index") - F.row_number().over(order))
        .groupBy("route", "block")
        .agg(F.min("period").alias("start"), F.max("period").alias("end"), F.count("*").alias("months"))
    )
    longest = Window.partitionBy("route").orderBy(F.desc("months"), F.desc("end"))
    return (
        runs.withColumn("pick", F.row_number().over(longest))
        .filter("pick = 1")
        .drop("pick", "block")
        .withColumn("flagged", F.col("months") >= 3)
    )


def screen(panel):
    data = exclude_kz(panel).filter(f"period BETWEEN 202401 AND {END} AND period != {MISSING}").cache()
    choices = candidates(data).cache()
    carriers = monthly_carriers(data, choices).cache()
    routes = choices.filter("status = 'rival'").select("route").distinct()
    matched = carriers.join(routes, "route")
    monthly = compare(matched, ["period", "month_index"]).cache()
    h1 = compare(matched.filter("month <= 6"), ["year"])
    runs = routes.join(streaks(monthly), "route", "left").fillna({"months": 0, "flagged": False})
    services = (
        carriers.filter("carrier = 'SQ'")
        .groupBy("period", "service")
        .agg(F.sum("departures").alias("flights"), F.sum("freight").alias("tons"))
        .withColumn("tons_per_flight", F.expr("tons / flights"))
    )
    return choices, carriers, monthly, h1, runs, services
