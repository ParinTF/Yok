import unittest

from invoice.vat import vat, with_vat


class Hidden(unittest.TestCase):
    def test_half_a_satang_goes_up(self):
        prices = ("118.5", "237.5", "461.5", "486.5", "487.5", "935.5", "2.50", "1000000.50")
        expected = ["8.30", "16.63", "32.31", "34.06", "34.13", "65.49", "0.18", "70000.04"]
        self.assertEqual([vat(price) for price in prices], expected)

    def test_numbers_and_totals(self):
        self.assertEqual((vat(2.5), vat(59), vat("0")), ("0.18", "4.13", "0.00"))
        self.assertEqual((with_vat("2.50"), with_vat(99.99)), ("2.68", "106.99"))
