"""Edge cases that can change a route decision even when the row count looks right."""

import unittest

from cargo.__main__ import session
from cargo.analysis import candidates, clean_table, compare, exclude_kz, monthly_carriers, streaks
from cargo.segments import fixed_comparison, reconcile


class PipelineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spark = session()

    @classmethod
    def tearDownClass(cls):
        cls.spark.stop()

    def test_only_full_row_copies_are_safe_to_drop(self):
        cols = "year month carrier usg_apt fg_apt type scheduled charter total airlineid".split()
        row = ("2024", "1", "SQ", "JFK", "FRA", "Seats", "20", "0", "20", "1")
        _, stats = clean_table(self.spark.createDataFrame([row, row], cols), "seats")
        self.assertEqual(stats.rows, 1)
        with self.assertRaisesRegex(ValueError, "duplicate keys"):
            clean_table(self.spark.createDataFrame([row, row[:-1] + ("2",)], cols), "seats")

    def test_kz_cutoff_includes_april(self):
        data = self.spark.sql(
            "SELECT * FROM VALUES ('KZ',202203),('KZ',202204),('SQ',202204) AS t(carrier, period)"
        )
        self.assertEqual(
            {tuple(r) for r in exclude_kz(data).collect()}, {("KZ", 202203), ("SQ", 202204)}
        )

    def test_thresholds_use_full_period_and_match_service(self):
        data = self.spark.sql("""
            SELECT * FROM VALUES
            ('X','SQ',30,150,0), ('X','A',29,145,0), ('X','A',1,5,0),
            ('X','B',29,145,0), ('X','C',30,149,570), ('X','D',30,150,600),
            ('X','E',30,150,1770), ('X','F',30,150,1800)
            AS t(route,carrier,departures,freight,seats)""")
        got = {r.carrier: (r.service, r.status) for r in candidates(data).collect()}
        self.assertEqual(got["A"], ("freighter", "rival"))
        self.assertEqual(got["B"][1], "too few flights")
        self.assertEqual(got["C"][0], "low cargo")
        self.assertEqual(got["D"][0], "unclear")
        self.assertEqual(got["E"][0], "unclear")
        self.assertEqual(got["F"], ("passenger", "different service"))

    def test_pool_by_flights_and_avoid_zero_denominator(self):
        data = self.spark.sql("""
            SELECT * FROM VALUES
            ('X','passenger',1,'SQ',1,10), ('X','passenger',1,'A',1,1),
            ('X','passenger',1,'B',9,99), ('Y','passenger',1,'SQ',1,10),
            ('Y','passenger',1,'A',2,0)
            AS t(route,service,period,carrier,departures,freight)""")
        got = {r.route: r for r in compare(data, ["period"]).collect()}
        self.assertEqual(got["X"].rival_tpf, 10)
        self.assertEqual(got["X"].gap_pct, 0)
        self.assertIsNone(got["Y"].gap_pct)

    def test_missing_month_breaks_run_and_threshold_is_inclusive(self):
        data = self.spark.sql("""
            SELECT * FROM VALUES
            ('X',202509,9,95,1,100,1), ('X',202510,10,95,1,100,1),
            ('X',202512,12,95,1,100,1), ('X',202601,13,96,1,100,1),
            ('Y',202512,12,95,1,100,1), ('Y',202601,13,94,1,100,1),
            ('Y',202602,14,92,1,100,1)
            AS t(route,period,month_index,sq_tons,sq_flights,rival_tons,rival_flights)""")
        got = {r.route: r for r in streaks(data).collect()}
        self.assertEqual((got["X"].months, got["X"].flagged), (2, False))
        self.assertEqual((got["Y"].months, got["Y"].flagged), (3, True))

    def test_review_ignores_old_run(self):
        data = self.spark.sql("""
            SELECT 'X' route, id period, id month_index, IF(id <= 3, 90, 100) sq_tons,
                   1 sq_flights, 100 rival_tons, 1 rival_flights FROM range(1, 16)""")
        self.assertEqual(streaks(data).count(), 0)

    def test_calendar_year_window_and_rank(self):
        data = self.spark.sql("""
            SELECT * FROM VALUES
            ('X','SQ',2024,1,202401,1,10,100,85),
            ('X','SQ',2025,1,202501,1,12,100,90),
            ('X','SQ',2025,2,202502,1,11,100,90),
            ('X','UA',2025,1,202501,1,14,100,70)
            AS t(route,carrier,year,month,period,departures,freight,seats,passengers)""")
        choices = self.spark.sql("""
            SELECT * FROM VALUES ('X','SQ','passenger','subject'),('X','UA','passenger','rival')
            AS t(route,carrier,service,status)""")
        got = monthly_carriers(data, choices).filter("carrier='SQ'").orderBy("period").collect()
        self.assertEqual(got[1].rank, 2)
        self.assertAlmostEqual(got[1].yoy_pct, 20)
        self.assertIsNone(got[2].prior_year_tpf)
        self.assertEqual(got[1].passenger_load_pct, 90)

    def test_units_reconcile_directions_and_detect_missing_rows(self):
        raw = self.spark.sql("""
            SELECT * FROM VALUES ('X',1,'SQ',2000,1), ('X',1,'SQ',1000,1)
            AS t(route,period,carrier,freight_lb,flights)""")
        totals = self.spark.sql("""
            SELECT * FROM VALUES ('X',1,'SQ',2,2), ('Y',1,'SQ',2,2)
            AS t(route,period,carrier,freight,departures)""")
        got = {r.route: r.match for r in reconcile(raw, totals).collect()}
        self.assertEqual(got, {"X": True, "Y": False})

    def test_fixed_comparison_drops_one_year_and_other_configurations(self):
        data = self.spark.sql("""
            SELECT * FROM VALUES
            ('X',2025,'SQ',1,30,300000,600000), ('X',2026,'SQ',1,30,300000,600000),
            ('X',2025,'A',1,30,600000,900000), ('X',2026,'A',1,30,600000,900000),
            ('X',2026,'A',2,10,900000,910000), ('X',2025,'B',1,30,300000,600000),
            ('X',2025,'C',1,29,200000,600000), ('X',2026,'C',1,30,200000,600000)
            AS t(route,year,carrier,config,flights,freight_lb,payload_lb)""")
        result = fixed_comparison(data).collect()
        self.assertEqual(len(result), 2)
        for row in result:
            self.assertEqual((row.rivals, row.gap_pct), ("A", -50.0))
