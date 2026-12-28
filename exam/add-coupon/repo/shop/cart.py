"""ตะกร้าสินค้า"""

from .money import baht


class CartError(Exception):
    """ใส่ของลงตะกร้าไม่ได้"""


class Cart:
    def __init__(self):
        self._lines = []

    def add(self, name, price, qty=1):
        if qty < 1:
            raise CartError(f"จำนวนต้องเป็น 1 ขึ้นไป: {qty}")
        self._lines.append((name, baht(price), qty))

    def total(self):
        return baht(sum(price * qty for _, price, qty in self._lines))
