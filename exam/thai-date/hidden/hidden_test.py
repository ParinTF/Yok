import unittest
from datetime import date

from importer.dates import parse_date


class Hidden(unittest.TestCase):
    def test_leap_days(self):
        for text in ("29/02/2567", " 29/02/2567 ", "29/02/2024"):
            self.assertEqual(parse_date(text), date(2024, 2, 29), text)

    def test_days_that_do_not_exist(self):
        for text in ("29/02/2568", "29/02/2566", "29/02/2025", "30/02/2567", "00/01/2569", "x"):
            with self.assertRaises(ValueError, msg=text):
                parse_date(text)
