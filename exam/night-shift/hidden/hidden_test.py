import unittest

from payroll.shift import at_night, worked
from payroll.wage import wage


class Hidden(unittest.TestCase):
    def test_the_reported_shift(self):
        self.assertEqual(worked("22:00", "06:00"), 420)
        self.assertEqual(wage("22:00", "06:00", 60), 420 + 8 * 20)

    def test_other_shifts_that_pass_midnight(self):
        for start, end, done, night in (
            ("18:00", "02:00", 420, 240),
            ("23:30", "07:15", 405, 390),
            ("16:00", "00:00", 420, 120),
            ("20:00", "08:00", 660, 480),
        ):
            self.assertEqual((worked(start, end), at_night(start, end)), (done, night), start)
        self.assertEqual(wage("20:00", "08:00", 60), 480 + 3 * 90 + 8 * 20)

    def test_day_shifts_did_not_change(self):
        self.assertEqual((worked("08:00", "17:00"), at_night("08:00", "17:00")), (480, 0))
        self.assertEqual(at_night("04:00", "13:00"), 120)
        self.assertEqual(at_night("14:00", "23:00"), 60)
