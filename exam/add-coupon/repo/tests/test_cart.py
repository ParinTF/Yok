import unittest
from decimal import Decimal

from shop.cart import Cart, CartError


class CartTest(unittest.TestCase):
    def test_total(self):
        cart = Cart()
        cart.add("แก้ว", "35.50", 2)
        cart.add("จาน", 20)
        self.assertEqual(cart.total(), Decimal("91.00"))

    def test_no_empty_lines(self):
        with self.assertRaises(CartError):
            Cart().add("แก้ว", 10, 0)
