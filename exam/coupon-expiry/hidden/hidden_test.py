import unittest
from datetime import date, datetime

from shop.coupons import Coupon, usable
from shop.reminders import ending_soon

LAST = Coupon("A", date(2026, 12, 31))
LATER = Coupon("B", date(2027, 1, 3))


class Hidden(unittest.TestCase):
    def test_all_of_the_last_day(self):
        for clock in ((0, 0), (0, 1), (14, 0), (23, 59, 59, 999999)):
            self.assertTrue(usable(LAST, datetime(2026, 12, 31, *clock)), clock)
        self.assertFalse(usable(LAST, datetime(2027, 1, 1)))
        self.assertTrue(usable(LAST, datetime(2026, 12, 1, 23, 0)))

    def test_reminds_until_the_end_of_the_last_day(self):
        for hour in (0, 9, 23):
            self.assertEqual(ending_soon([LATER, LAST], datetime(2026, 12, 31, hour, 30)), [LAST, LATER])
        self.assertEqual(ending_soon([LATER, LAST], datetime(2027, 1, 1, 0, 0)), [LATER])

    def test_the_days_count_from_today(self):
        for hour in (0, 23):
            self.assertEqual(ending_soon([LATER, LAST], datetime(2026, 12, 28, hour, 0)), [LAST])
            self.assertEqual(ending_soon([LATER, LAST], datetime(2026, 12, 27, hour, 0)), [])
