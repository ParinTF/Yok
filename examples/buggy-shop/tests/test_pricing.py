import unittest

from shop.pricing import subtotal, total_with_vat


class PricingTest(unittest.TestCase):
    def test_small_order_pays_full_price(self):
        self.assertEqual(subtotal(100, 3), 300)

    def test_large_order_gets_the_discount(self):
        self.assertEqual(subtotal(100, 20), 1800)

    def test_vat_is_added(self):
        self.assertEqual(total_with_vat(100, 1), 107)


if __name__ == "__main__":
    unittest.main()
