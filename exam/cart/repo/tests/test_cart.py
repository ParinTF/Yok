import unittest

from store.cart import Cart


class CartTest(unittest.TestCase):
    def test_total(self):
        cart = Cart([{"name": "ส้ม", "price": 10, "qty": 2}])
        cart.add("มะม่วง", 25)
        self.assertEqual(cart.total(), 45)
