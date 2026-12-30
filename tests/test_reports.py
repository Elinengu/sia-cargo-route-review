"""Regression checks for the local tables produced by make all."""

import csv
import json
import unittest

from cargo.fetch import ROOT

TABLES = ROOT / "reports/tables"


def rows(name):
    with (TABLES / f"{name}.csv").open() as stream:
        return list(csv.DictReader(stream))


@unittest.skipUnless((TABLES / "audit.json").is_file(), "Run make all to generate the report tables")
class ReportTests(unittest.TestCase):
    def test_join_accounting(self):
        audit = json.loads((TABLES / "audit.json").read_text())
        self.assertEqual(sum(d["input"] for d in audit["tables"].values()), 875369)
        self.assertEqual(audit["joined"], 289055)
        for name in ("freight", "seats", "passengers"):
            table = audit["tables"][name]
            self.assertEqual(table["keys"] + table["exact_copies"], table["input"])
            self.assertEqual(table["matched"] + len(audit["orphans"][name]), table["keys"])
            self.assertEqual(table["matched"] + table["missing_on_departures"], audit["joined"])

    def test_route_screen(self):
        review = rows("review")
        self.assertEqual(len(review), 4)
        flagged = [r for r in review if r["flagged"] == "True"]
        self.assertEqual(
            [(r["route"], r["start"], r["months"]) for r in flagged], [("JFK-FRA", "202601", "6")]
        )
        monthly = rows("monthly")
        self.assertEqual(len(monthly), 4 * 29)
        self.assertFalse(any(r["period"] == "202511" for r in monthly))
        halves = rows("first_half")
        self.assertTrue(all(r["sq_months"] == r["rival_months"] == "6" for r in halves))
        gaps = {r["route"]: round(float(r["gap_pct"]), 1) for r in halves if r["year"] == "2026"}
        self.assertEqual(gaps, {"JFK-FRA": -42.6, "ANC-HKG": -0.1, "LAX-NRT": 11.6, "SFO-SIN": 179.3})

    def test_short_tons_and_configuration(self):
        checks = rows("sq_units")
        self.assertEqual(len(checks), 356)
        self.assertTrue(all(r["match"] == "True" for r in checks))
        anc = [r for r in checks if r["route"] == "ANC-HKG" and r["period"].startswith("2026")]
        self.assertEqual(sum(int(r["freight_lb"]) for r in anc), 20199509)
        lh = [r for r in rows("configuration") if r["carrier"] == "LH" and r["config"] == "2"]
        self.assertEqual([int(r["flights"]) for r in lh if r["year"] >= "2025"], [1, 98])
        fixed = [r for r in rows("fixed_comparison") if r["route"] == "JFK-FRA"]
        self.assertEqual([(r["config"], r["rivals"]) for r in fixed], [("1", "DL LH")] * 2)

    def test_freighter_direction_changes_the_anchorage_comparison(self):
        rows_2026 = [
            r for r in rows("fixed_direction") if r["year"] == "2026" and r["route"] == "ANC-HKG"
        ]
        self.assertEqual(len(rows_2026), 1)
        row = rows_2026[0]
        self.assertEqual((row["direction"], row["sq_flights"], row["config"]), ("HKG-ANC", "108", "2"))
        self.assertEqual(len(row["rivals"].split()), 6)
        self.assertAlmostEqual(float(row["gap_pct"]), -21.38, places=2)
