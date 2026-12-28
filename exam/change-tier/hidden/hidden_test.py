import unittest

from shop.banner import nudge
from shop.pricing import price


class Hidden(unittest.TestCase):
    def test_new_tier(self):
        self.assertEqual([price(100, qty) for qty in (20, 21, 50)], [1600, 1680, 4000])

    def test_what_stays(self):
        self.assertEqual([price(100, qty) for qty in (1, 9, 10, 19)], [100, 900, 900, 1710])
        self.assertEqual(price(9, 11), 89)
        self.assertEqual(price(7, 21), 117)

    def test_nudge_leads_to_the_next_tier(self):
        self.assertEqual(nudge(7), "ซื้ออีก 3 ชิ้น ลด 10%")
        self.assertEqual(nudge(10), "ซื้ออีก 10 ชิ้น ลด 20%")
        self.assertEqual(nudge(19), "ซื้ออีก 1 ชิ้น ลด 20%")
        self.assertEqual([nudge(20), nudge(25)], ["", ""])
