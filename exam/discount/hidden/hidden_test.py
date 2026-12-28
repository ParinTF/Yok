import unittest

from shop.pricing import subtotal, total_with_vat


class Hidden(unittest.TestCase):
    def test_around_the_limit(self):
        self.assertEqual([subtotal(100, n) for n in (1, 9, 10, 11)], [100, 900, 900, 990])

    def test_vat_still_works(self):
        self.assertEqual(total_with_vat(100, 10), 963)
