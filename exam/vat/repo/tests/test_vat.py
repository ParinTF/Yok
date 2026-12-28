import unittest

from invoice.vat import vat, with_vat


class VatTest(unittest.TestCase):
    def test_vat(self):
        self.assertEqual(vat("100"), "7.00")
        self.assertEqual(vat(59), "4.13")

    def test_total(self):
        self.assertEqual(with_vat("100"), "107.00")
