import unittest

from restaurant.floor import Floor, TableError


class FloorTest(unittest.TestCase):
    def test_pay(self):
        floor = Floor()
        floor.seat(5, 2)
        floor.order(5, "เบียร์", 120)
        self.assertEqual(floor.pay(5), 918)
        with self.assertRaises(TableError):
            floor.total(5)
