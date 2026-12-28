import unittest

from dorm.bill import bill, power_cost, water_cost


class Hidden(unittest.TestCase):
    def test_power_goes_past_the_last_number(self):
        self.assertEqual(power_cost(99980, 35), 440)
        self.assertEqual(power_cost(99999, 0), 8)

    def test_water_does_too(self):
        self.assertEqual(water_cost(9990, 20), 540)
        self.assertEqual(water_cost(9999, 0), 100)

    def test_other_months_stay_the_same(self):
        self.assertEqual((power_cost(100, 100), power_cost(0, 99999)), (0, 799992))
        self.assertEqual((water_cost(100, 100), water_cost(100, 110)), (100, 180))

    def test_total(self):
        lines, total = bill(4500, (99980, 35), (9990, 20))
        self.assertEqual(total, 5480)
        self.assertEqual(lines[1:], ["ค่าไฟ 99980-00035 440", "ค่าน้ำ 9990-0020 540"])
