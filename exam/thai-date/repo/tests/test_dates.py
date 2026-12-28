import unittest
from datetime import date

from importer.dates import parse_date


class DatesTest(unittest.TestCase):
    def test_buddhist_year(self):
        self.assertEqual(parse_date("05/12/2569"), date(2026, 12, 5))

    def test_christian_year(self):
        self.assertEqual(parse_date("05/12/2026"), date(2026, 12, 5))

    def test_nonsense(self):
        with self.assertRaises(ValueError):
            parse_date("31/04/2569")
