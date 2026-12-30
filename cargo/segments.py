"""Use T-100 as a cross-check, preserving the membership of the original route screen."""

import shutil
import tempfile
import zipfile
from pathlib import Path

from pyspark.sql import functions as F

from .analysis import END, MIN_FLIGHTS, MISSING, require
from .fetch import FIELDS, MEMBER, RAW


def load_segments(spark, folder):
    for year in range(2024, 2027):
        with zipfile.ZipFile(RAW / f"t100_{year}.zip") as archive:
            with archive.open(MEMBER) as source, (folder / f"{year}.csv").open("wb") as target:
                shutil.copyfileobj(source, target)
    raw = spark.read.csv(str(folder), header=True, mode="FAILFAST")
    require(raw.columns == FIELDS, "Unexpected TranStats columns. See cargo.fetch.FIELDS")
    return (
        raw.selectExpr(
            "int(year) as year",
            "int(month) as month",
            "carrier",
            "origin",
            "dest",
            "int(aircraft_config) as config",
            "bigint(departures_performed * 1.0) as flights",
            "bigint(freight * 1.0) as freight_lb",
            "bigint(payload * 1.0) as payload_lb",
        )
        .withColumn("period", F.expr("year * 100 + month"))
        .filter(f"flights > 0 AND period BETWEEN 202401 AND {END} AND period != {MISSING}")
        .withColumn("direction", F.concat_ws("-", "origin", "dest"))
    )


def reconcile(segments, carriers):
    keys = ["route", "period", "carrier"]
    actual = segments.groupBy(*keys).agg(
        F.sum("freight_lb").alias("freight_lb"), F.sum("flights").alias("segment_flights")
    )
    reported = carriers.select(*keys, "freight", "departures")
    return (
        reported.join(actual, keys, "full")
        .withColumn("tons_from_lb", F.expr("freight_lb / 2000"))
        .withColumn("difference_tons", F.expr("tons_from_lb - freight"))
        .withColumn(
            "match",
            F.expr("coalesce(abs(difference_tons) <= 0.5 AND departures = segment_flights, false)"),
        )
    )


def aggregate(segments, keys):
    return (
        segments.groupBy(*keys)
        .agg(
            F.sum("flights").alias("flights"),
            F.sum("freight_lb").alias("freight_lb"),
            F.sum("payload_lb").alias("payload_lb"),
        )
        .withColumn("tons_per_flight", F.expr("freight_lb / 2000 / flights"))
        # Only dedicated cargo configurations have no competing passenger payload.
        .withColumn(
            "cargo_weight_pct", F.expr("IF(config = 2, 100 * try_divide(freight_lb, payload_lb), NULL)")
        )
    )


def fixed_comparison(h1, *, directional=False):
    """Require at least 30 flights in the same configuration in each first half."""
    active = h1.filter("year IN (2025, 2026)")
    dimensions = ["route", "direction", "config"] if directional else ["route", "config"]
    keys = [*dimensions, "carrier"]
    common = (
        active.groupBy(*keys, "year")
        .agg(F.sum("flights").alias("flights"))
        .filter(F.col("flights") >= MIN_FLIGHTS)
        .groupBy(*keys)
        .agg(F.count("*").alias("years"))
        .filter("years = 2")
        .drop("years")
    )
    both = active.join(common, keys)
    by = [*dimensions, "year"]
    sq = aggregate(both.filter("carrier = 'SQ'"), by)
    peers = (
        both.filter("carrier != 'SQ'")
        .groupBy(*by)
        .agg(
            F.concat_ws(" ", F.sort_array(F.collect_set("carrier"))).alias("rivals"),
            F.sum("flights").alias("rival_flights"),
            F.sum("freight_lb").alias("rival_lb"),
        )
    )
    return (
        sq.join(peers, by)
        .select(
            *by,
            F.col("flights").alias("sq_flights"),
            F.col("tons_per_flight").alias("sq_tpf"),
            "rivals",
            "rival_flights",
            F.expr("rival_lb / 2000 / rival_flights").alias("rival_tpf"),
        )
        .withColumn("gap_pct", F.expr("100 * (try_divide(sq_tpf, rival_tpf) - 1)"))
    )


def validate_segments(spark, carriers, write_table):
    with tempfile.TemporaryDirectory() as temp:
        segments = load_segments(spark, Path(temp))
        members = carriers.select("route", "carrier").distinct()
        # Use the entire route roster, including months missing from one of the releases.
        directions = members.withColumn(
            "direction",
            F.explode(F.array(F.col("route"), F.expr("concat_ws('-', reverse(split(route, '-')))"))),
        )
        selected = segments.join(F.broadcast(directions), ["carrier", "direction"]).cache()
        check = reconcile(selected, carriers).cache()
        sq = check.filter("carrier='SQ'")
        require(
            sq.count() == 356 and not sq.filter("NOT match").take(1),
            "T-100 no longer reconciles to the SQ snapshot. Review coverage and units.",
        )
        write_table("sq_units", sq, ["route", "period"])
        write_table(
            "rival_differences",
            check.filter("carrier != 'SQ' AND NOT match"),
            ["route", "period", "carrier"],
        )

        paired = members.filter("carrier != 'SQ'").select("route").distinct()
        matched = selected.join(paired, "route")
        h1 = matched.filter("month <= 6")
        write_table("fixed_comparison", fixed_comparison(h1), ["route", "config", "year"])
        write_table(
            "fixed_direction",
            fixed_comparison(h1, directional=True),
            ["route", "direction", "config", "year"],
        )
        for name, keys in [
            ("direction", ["route", "year", "direction", "carrier", "config"]),
            ("configuration", ["route", "year", "carrier", "config"]),
        ]:
            write_table(name, aggregate(h1, keys), keys)
        keys = ["route", "period", "carrier", "config"]
        write_table("jfk_mix", aggregate(matched.filter("route = 'JFK-FRA'"), keys), keys)
        keys = ["period", "direction", "config"]
        write_table("sq_segments", aggregate(selected.filter("carrier = 'SQ'"), keys), keys)
        check.unpersist()
        selected.unpersist()
        print("Reconciled 356 SQ route-months to T-100 in pounds", flush=True)
