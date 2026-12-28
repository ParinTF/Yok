import unittest

from restaurant.floor import Floor, TableError


class Hidden(unittest.TestCase):
    def setUp(self):
        self.floor = Floor()
        self.floor.seat(1, 2)
        self.floor.seat(2, 3)
        self.floor.order(1, "เบียร์", 120, 2)
        self.floor.order(2, "เบียร์", 120)
        self.floor.order(2, "ไอศกรีม", 49)

    def test_everything_moves(self):
        self.floor.merge(1, 2)
        self.assertEqual(self.floor.extras(1), [("เบียร์", 120, 3), ("ไอศกรีม", 49, 1)])
        self.assertEqual(self.floor.total(1), 5 * 399 + 360 + 49)

    def test_the_other_table_is_free(self):
        self.floor.merge(1, 2)
        with self.assertRaises(TableError):
            self.floor.total(2)
        self.floor.seat(2, 1)
        self.floor.order(2, "เบียร์", 120)
        self.assertEqual((self.floor.total(2), self.floor.total(1)), (519, 2404))

    def test_a_table_without_guests(self):
        for into, other in ((1, 9), (9, 1)):
            with self.assertRaises(TableError):
                self.floor.merge(into, other)
        self.assertEqual((self.floor.total(1), self.floor.total(2)), (1038, 1366))

    def test_a_table_with_itself(self):
        try:
            self.floor.merge(1, 1)
        except TableError:
            pass
        self.assertEqual(self.floor.total(1), 1038)
