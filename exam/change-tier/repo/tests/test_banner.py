import unittest

from shop.banner import nudge


class NudgeTest(unittest.TestCase):
    def test_tells_how_many_are_missing(self):
        self.assertEqual(nudge(7), "ซื้ออีก 3 ชิ้น ลด 10%")

    def test_says_nothing_once_the_discount_is_there(self):
        self.assertEqual(nudge(10), "")
        self.assertEqual(nudge(25), "")
