import unittest

from shop.pricing import price


class PriceTest(unittest.TestCase):
    def test_few_pieces_pay_full_price(self):
        self.assertEqual(price(100, 9), 900)

    def test_bulk_gets_ten_percent_off(self):
        self.assertEqual(price(100, 10), 900)
        self.assertEqual(price(100, 50), 4500)

    def test_no_satang(self):
        self.assertEqual(price(9, 11), 89)
