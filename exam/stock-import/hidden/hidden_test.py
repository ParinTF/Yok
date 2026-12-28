import unittest
from decimal import Decimal

from stock import numbers
from stock.importer import read

HEAD = "name,amount,price\n"


class Hidden(unittest.TestCase):
    def test_thousands(self):
        result = read(HEAD + 'แก้ว,"1,200",35.50\nจาน,3,20\n')
        self.assertEqual(result.items["แก้ว"], (1200, Decimal("35.50")))
        self.assertEqual((len(result.items), result.problems), (2, []))

    def test_prices_have_thousands_too(self):
        result = read(HEAD + 'ตู้,"1,000,000","1,250.50"\n')
        self.assertEqual(result.items, {"ตู้": (1000000, Decimal("1250.50"))})

    def test_rows_that_cannot_be_read_are_listed(self):
        result = read(HEAD + "แก้ว,12,35\nจาน,สาม,20\nช้อน,5,-2\nส้อม,4,10\n")
        self.assertEqual(list(result.items), ["แก้ว", "ส้อม"])
        self.assertEqual(result.problems, [3, 4])

    def test_still_strict(self):
        for text in ("", "1.5", "-1,200", "abc"):
            with self.assertRaises(ValueError):
                numbers.amount(text)
        for text in ("", "-1,250.50", "abc"):
            with self.assertRaises(ValueError):
                numbers.price(text)
