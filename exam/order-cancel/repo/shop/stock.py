"""ของในคลัง"""


class OutOfStock(Exception):
    """ของไม่พอ"""


class Stock:
    def __init__(self, amounts):
        self._amounts = dict(amounts)

    def left(self, item):
        return self._amounts.get(item, 0)

    def take(self, lines):
        """หยิบของตามรายการ ถ้าของไม่พอแม้แต่อย่างเดียวจะไม่หยิบเลย"""
        short = [item for item, qty in lines.items() if self.left(item) < qty]
        if short:
            raise OutOfStock(", ".join(short))
        for item, qty in lines.items():
            self._amounts[item] -= qty

    def put_back(self, lines):
        for item, qty in lines.items():
            self._amounts[item] = self.left(item) + qty
