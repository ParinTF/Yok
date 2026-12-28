import unittest
from datetime import datetime, timezone

from sales.report import busiest_hour, by_day, by_month
from sales.store import THAI, Sale, sell


def thai(day, hour, baht=100, month=3):
    return sell(baht, datetime(2026, month, day, hour, 30, tzinfo=THAI))


class Hidden(unittest.TestCase):
    def test_after_midnight_is_the_new_day(self):
        self.assertEqual(by_day([thai(5, 2), thai(4, 23)]), {"2026-03-04": 100, "2026-03-05": 100})
        self.assertEqual(by_day([thai(5, hour) for hour in range(24)]), {"2026-03-05": 2400})

    def test_the_first_night_belongs_to_the_new_month(self):
        self.assertEqual(
            by_month([thai(1, 2, month=4), thai(31, 23)]), {"2026-03": 100, "2026-04": 100}
        )
        new_year = sell(50, datetime(2027, 1, 1, 0, 5, tzinfo=THAI))
        self.assertEqual(
            (by_day([new_year]), by_month([new_year])), ({"2027-01-01": 50}, {"2027-01": 50})
        )

    def test_hours_are_thai_too(self):
        self.assertEqual(busiest_hour([thai(5, 19), thai(6, 19), thai(6, 2)]), 19)
        self.assertEqual(busiest_hour([thai(5, 23), thai(5, 1)]), 1)

    def test_the_time_stays_utc_inside(self):
        sale = thai(5, 2)
        self.assertEqual(sale, Sale(datetime(2026, 3, 4, 19, 30, tzinfo=timezone.utc), 100))
        self.assertEqual(sale.at.utcoffset().total_seconds(), 0)
