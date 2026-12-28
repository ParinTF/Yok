import unittest

from payroll.shift import at_night, worked
from payroll.wage import wage


class WageTest(unittest.TestCase):
    def test_day_shift(self):
        self.assertEqual(worked("08:00", "17:00"), 480)
        self.assertEqual(wage("08:00", "17:00", 60), 480)

    def test_overtime(self):
        self.assertEqual(wage("08:00", "19:00", 60), 480 + 2 * 90)

    def test_night_allowance(self):
        self.assertEqual(at_night("04:00", "13:00"), 120)
        self.assertEqual(at_night("14:00", "23:00"), 60)
        self.assertEqual(wage("14:00", "23:00", 60), 480 + 20)
