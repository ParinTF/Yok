import unittest

from payroll.shifts import worked
from payroll.wages import daily_pay


class WagesTest(unittest.TestCase):
    def test_a_normal_day(self):
        self.assertEqual(daily_pay(8 * 60, 17 * 60, 6000), 48000)

    def test_a_short_day_in_quarters(self):
        self.assertEqual(daily_pay(8 * 60, 10 * 60 + 14, 6000), 12000)

    def test_over_midnight(self):
        self.assertEqual(worked(22 * 60, 6 * 60), 420)
