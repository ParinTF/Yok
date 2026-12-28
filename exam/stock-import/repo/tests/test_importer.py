import unittest
from decimal import Decimal

from stock import numbers
from stock.importer import read


class ImporterTest(unittest.TestCase):
    def test_reads_every_row(self):
        result = read("name,amount,price\nแก้ว,12,35.50\nจาน,3,20\n")
        self.assertEqual(result.items, {"แก้ว": (12, Decimal("35.50")), "จาน": (3, Decimal(20))})
        self.assertEqual(result.problems, [])

    def test_no_negative_numbers(self):
        for read_number in (numbers.amount, numbers.price):
            with self.assertRaises(ValueError):
                read_number("-1")
