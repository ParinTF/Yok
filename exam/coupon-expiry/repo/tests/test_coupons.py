import unittest
from datetime import date, datetime

from shop.coupons import Coupon, usable
from shop.reminders import ending_soon

NEW_YEAR = Coupon("NY", date(2026, 12, 31))
SONGKRAN = Coupon("SK", date(2027, 4, 15))


class CouponTest(unittest.TestCase):
    def test_before_and_after(self):
        self.assertTrue(usable(NEW_YEAR, datetime(2026, 12, 30, 9, 0)))
        self.assertFalse(usable(NEW_YEAR, datetime(2027, 1, 2, 9, 0)))

    def test_reminds_only_about_the_next_days(self):
        self.assertEqual(ending_soon([SONGKRAN, NEW_YEAR], datetime(2026, 12, 29, 8, 0)), [NEW_YEAR])
        self.assertEqual(ending_soon([SONGKRAN, NEW_YEAR], datetime(2026, 12, 1, 8, 0)), [])
