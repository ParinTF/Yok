"""โต๊ะในร้านบุฟเฟต์"""

PRICE_PER_HEAD = 399


class TableError(Exception):
    """ทำแบบนั้นกับโต๊ะนี้ไม่ได้"""


class Floor:
    def __init__(self):
        self._tables = {}

    def seat(self, number, guests):
        if number in self._tables:
            raise TableError(f"โต๊ะ {number} มีคนนั่งอยู่")
        self._tables[number] = {"guests": guests, "extras": {}}

    def order(self, number, name, price, qty=1):
        """ของที่สั่งเพิ่มนอกบุฟเฟต์"""
        extras = self._table(number)["extras"]
        extras[name, price] = extras.get((name, price), 0) + qty

    def extras(self, number):
        """[(ชื่อ, ราคา, จำนวน)] เรียงตามชื่อ"""
        found = self._table(number)["extras"].items()
        return sorted((name, price, qty) for (name, price), qty in found)

    def total(self, number):
        extras = sum(price * qty for _, price, qty in self.extras(number))
        return self._table(number)["guests"] * PRICE_PER_HEAD + extras

    def pay(self, number):
        """เก็บเงินแล้วโต๊ะว่าง คืนยอดที่เก็บ"""
        total = self.total(number)
        del self._tables[number]
        return total

    def merge(self, into, other):
        """ย้ายทุกอย่างของโต๊ะ other ไปโต๊ะ into"""
        if into == other:
            raise TableError(f"โต๊ะ {into} รวมกับตัวเองไม่ได้")
        target, source = self._table(into), self._table(other)
        target["guests"] += source["guests"]
        for (name, price), qty in source["extras"].items():
            self.order(into, name, price, qty)
        del self._tables[other]

    def _table(self, number):
        if number not in self._tables:
            raise TableError(f"โต๊ะ {number} ไม่มีลูกค้า")
        return self._tables[number]
