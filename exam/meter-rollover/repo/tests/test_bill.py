import unittest

from dorm.bill import bill


class BillTest(unittest.TestCase):
    def test_a_normal_month(self):
        lines, total = bill(4500, (1200, 1290), (310, 318))
        self.assertEqual(lines[1:], ["ค่าไฟ 01200-01290 720", "ค่าน้ำ 0310-0318 144"])
        self.assertEqual(total, 5364)

    def test_water_has_a_minimum(self):
        self.assertEqual(bill(4500, (10, 10), (310, 311))[1], 4600)
