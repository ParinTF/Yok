import unittest

from payroll.overtime import overtime_pay


def at(hour, minute=0):
    return hour * 60 + minute


class Hidden(unittest.TestCase):
    def test_an_hour_and_a_half(self):
        self.assertEqual(overtime_pay(at(8), at(18, 30), 6000), 13500)
        self.assertEqual(overtime_pay(at(8), at(18, 30), 6000, holiday=True), 27000)
        self.assertEqual(overtime_pay(at(8), at(18, 30), 6000, True), 27000)

    def test_no_more_than_eight_hours(self):
        for end in (at(12), at(16), at(17)):
            self.assertEqual(overtime_pay(at(8), end, 6000), 0)
            self.assertEqual(overtime_pay(at(8), end, 6000, holiday=True), 0)

    def test_only_whole_quarters_count(self):
        self.assertEqual(overtime_pay(at(8), at(17, 14), 6000), 0)
        self.assertEqual(overtime_pay(at(8), at(17, 15), 6000), 2250)
        self.assertEqual(overtime_pay(at(8), at(18, 20), 6000), 11250)
        self.assertEqual(overtime_pay(at(8), at(18, 29), 8000, holiday=True), 30000)

    def test_over_midnight(self):
        self.assertEqual(overtime_pay(at(20), at(6, 10), 6000), 9000)
