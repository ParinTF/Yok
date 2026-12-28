import unittest
from decimal import Decimal

from shop.coupons import CouponError, pay


class Hidden(unittest.TestCase):
    def test_new50(self):
        self.assertEqual(pay(Decimal(300), "NEW50"), 250)
        self.assertEqual(pay(Decimal("1000.25"), "NEW50"), Decimal("950.25"))
        with self.assertRaises(CouponError):
            pay(Decimal("299.99"), "NEW50")

    def test_vip10(self):
        self.assertEqual(pay(Decimal(100), "VIP10"), 90)
        self.assertEqual(pay(Decimal(2000), "VIP10"), 1800)
        self.assertEqual(pay(Decimal(5000), "VIP10"), 4800)

    def test_money_is_rounded_like_everywhere_else(self):
        paid = pay(Decimal("99.99"), "VIP10")
        self.assertEqual((paid, paid.as_tuple().exponent), (Decimal("89.99"), -2))
        self.assertEqual(pay(Decimal("0.05"), "VIP10"), Decimal("0.05"))
        self.assertEqual(str(pay(Decimal(300), "NEW50")), "250.00")

    def test_codes_can_be_typed_loosely(self):
        self.assertEqual(pay(Decimal(300), " new50 "), 250)
        self.assertEqual(pay(Decimal(100), "Vip10"), 90)

    def test_unknown_codes(self):
        for code in ("", "NEW500", "VIP"):
            with self.assertRaises(CouponError):
                pay(Decimal(1000), code)
