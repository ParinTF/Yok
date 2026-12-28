import unittest

from shop.orders import Order, OrderError
from shop.stock import OutOfStock, Stock


class OrdersTest(unittest.TestCase):
    def setUp(self):
        self.stock = Stock({"แก้ว": 10, "จาน": 5})

    def test_order_takes_from_stock(self):
        Order(self.stock, {"แก้ว": 3})
        self.assertEqual(self.stock.left("แก้ว"), 7)

    def test_all_or_nothing(self):
        with self.assertRaises(OutOfStock):
            Order(self.stock, {"แก้ว": 3, "จาน": 6})
        self.assertEqual(self.stock.left("แก้ว"), 10)

    def test_pay_before_ship(self):
        order = Order(self.stock, {"จาน": 1})
        with self.assertRaises(OrderError):
            order.ship()
        order.pay()
        order.ship()
        self.assertEqual(order.status, "shipped")

    def test_cancel(self):
        Order(self.stock, {"แก้ว": 3}).cancel()
        self.assertEqual(self.stock.left("แก้ว"), 10)
