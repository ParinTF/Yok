import unittest
from datetime import datetime

from sales.report import busiest_hour, by_day, by_month
from sales.store import THAI, sell


def thai(day, hour, baht=100, month=3):
    return sell(baht, datetime(2026, month, day, hour, tzinfo=THAI))


class ReportTest(unittest.TestCase):
    def test_days(self):
        self.assertEqual(
            by_day([thai(6, 12), thai(5, 12), thai(5, 13)]), {"2026-03-05": 200, "2026-03-06": 100}
        )

    def test_months(self):
        self.assertEqual(
            by_month([thai(5, 12), thai(5, 12, month=4)]), {"2026-03": 100, "2026-04": 100}
        )

    def test_nothing_sold(self):
        self.assertEqual((by_day([]), by_month([]), busiest_hour([])), ({}, {}, None))
