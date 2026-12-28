import unittest

from store.cart import Cart


class Hidden(unittest.TestCase):
    def test_carts_do_not_share_items(self):
        first = Cart()
        first.add("ส้ม", 10)
        self.assertEqual((Cart().items, Cart().total(), first.total()), ([], 0, 10))

    def test_given_items_are_left_alone(self):
        given = [{"name": "ส้ม", "price": 10, "qty": 1}]
        cart = Cart(given)
        cart.add("มะม่วง", 25)
        cart.add("ส้ม", 10)
        self.assertEqual(given, [{"name": "ส้ม", "price": 10, "qty": 1}])
        self.assertEqual(cart.total(), 45)

    def test_same_item_is_counted_once(self):
        cart = Cart()
        cart.add("ส้ม", 10)
        cart.add("ส้ม", 10, 2)
        self.assertEqual([item["qty"] for item in cart.items], [3])
