"""Run the analysis from cached inputs. See cargo.fetch for downloads."""

import argparse
import csv
import json
import os
import sys

from pyspark.sql import SparkSession
from pyspark.sql import functions as F

from .analysis import load_panel, screen
from .fetch import ROOT

OUTPUT = ROOT / "reports/tables"


def session():
    os.environ.setdefault("SPARK_LOCAL_IP", "127.0.0.1")
    os.environ.setdefault("PYSPARK_PYTHON", sys.executable)
    return (
        SparkSession.builder.master("local[4]")
        .appName("SQ route review")
        .config("spark.ui.enabled", "false")
        .config("spark.sql.shuffle.partitions", 8)
        .config("spark.ui.showConsoleProgress", "false")
        .config("spark.sql.session.timeZone", "UTC")
        .getOrCreate()
    )


def write_table(name, frame, order):
    # Only the small, SQ-specific reporting tables leave Spark.
    with (OUTPUT / (name + ".csv")).open("w", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(frame.columns)
        for row in frame.orderBy(*order).collect():
            writer.writerow(round(x, 6) if isinstance(x, float) else x for x in row)


def build(spark, summary_only):
    OUTPUT.mkdir(parents=True, exist_ok=True)
    panel, audit = load_panel(spark)
    print(f"Validated {audit['joined']:,} departure keys. SQ controls {audit['sq_h1_2026']}", flush=True)
    choices, carriers, monthly, h1, runs, services = screen(panel)
    coverage = (
        choices.filter("status='rival'")
        .agg(
            F.countDistinct("route").alias("routes"),
            F.countDistinct("carrier").alias("rivals"),
            F.count("*").alias("rival_route_pairs"),
        )
        .first()
    )
    audit["coverage"] = coverage.asDict()
    audit["sq_routes"] = choices.filter("status='subject'").count()
    audit["screen_months"] = carriers.select("period").distinct().count()
    audit["kz_check"] = [
        r.asDict()
        for r in panel.filter("carrier='KZ' AND period BETWEEN 202202 AND 202205")
        .groupBy("period")
        .agg(F.sum("departures").alias("flights"), F.sum("freight").alias("tons"))
        .orderBy("period")
        .collect()
    ]
    with (OUTPUT / "audit.json").open("w") as stream:
        json.dump(audit, stream, indent=2)
        stream.write("\n")
    write_table("eligibility", choices, ["route", "carrier"])
    write_table("carrier_months", carriers, ["route", "period", "carrier"])
    write_table("monthly", monthly.drop("month_index"), ["route", "period"])
    write_table("first_half", h1, ["route", "year"])
    write_table("review", runs, ["route"])
    write_table("sq_service", services, ["period", "service"])
    print(f"Compared {coverage.routes} routes against {coverage.rivals} distinct rivals", flush=True)
    if not summary_only:
        from .segments import validate_segments

        validate_segments(spark, carriers, write_table)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--summary-only", action="store_true", help="Run without directional T-100 files."
    )
    parser.add_argument("--no-charts", action="store_true")
    args = parser.parse_args()
    spark = session()
    try:
        build(spark, args.summary_only)
    finally:
        spark.stop()
    if not args.no_charts:
        from .charts import render

        render()


if __name__ == "__main__":
    main()
