"""ตะกร้าสินค้า"""


class Cart:
    """items คือของที่มีอยู่แล้ว เช่น ตอนโหลดตะกร้าเดิมกลับมา รายการที่ส่งเข้ามาจะไม่ถูกแก้"""

    def __init__(self, items=()):
        self.items = [dict(item) for item in items]

    def add(self, name, price, qty=1):
        for item in self.items:
            if item["name"] == name:
                item["qty"] += qty
                return
        self.items.append({"name": name, "price": price, "qty": qty})

    def total(self):
        return sum(item["price"] * item["qty"] for item in self.items)
