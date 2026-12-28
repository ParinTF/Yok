import unittest

from shop.orders import Order, OrderError
from shop.stock import Stock


class Hidden(unittest.TestCase):
    def setUp(self):
        self.stock = Stock({"แก้ว": 10})
        self.order = Order(self.stock, {"แก้ว": 3})

    def test_cancel_again_changes_nothing(self):
        self.order.pay()
        for _ in range(3):
            self.order.cancel()
        self.assertEqual((self.stock.left("แก้ว"), self.order.status), (10, "cancelled"))

    def test_a_shipped_order_stays_shipped(self):
        self.order.pay()
        self.order.ship()
        with self.assertRaises(OrderError):
            self.order.cancel()
        self.assertEqual((self.stock.left("แก้ว"), self.order.status), (7, "shipped"))

    def test_nothing_happens_after_a_cancel(self):
        self.order.cancel()
        with self.assertRaises(OrderError):
            self.order.pay()
        self.assertEqual(self.order.status, "cancelled")
