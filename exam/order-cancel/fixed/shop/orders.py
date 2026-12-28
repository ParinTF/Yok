"""ออเดอร์หนึ่งใบ เดินหน้าจาก new เป็น paid แล้วเป็น shipped

ยกเลิกได้จนกว่าจะส่งของ พอยกเลิกแล้วของกลับเข้าคลัง และใบนั้นทำอะไรต่อไม่ได้อีก
สั่งสิ่งที่ทำไม่ได้ในตอนนั้นจะได้ OrderError โดยไม่มีอะไรเปลี่ยน ยกเว้นยกเลิกซ้ำ ซึ่งไม่ถือว่าผิด
"""


class OrderError(Exception):
    """ทำสิ่งนี้กับออเดอร์ที่อยู่ในสถานะนี้ไม่ได้"""


class Order:
    def __init__(self, stock, lines):
        stock.take(lines)
        self._stock = stock
        self.lines = dict(lines)
        self.status = "new"

    def pay(self):
        self._need("new")
        self.status = "paid"

    def ship(self):
        self._need("paid")
        self.status = "shipped"

    def cancel(self):
        if self.status == "cancelled":
            return
        self._need("new", "paid")
        self._stock.put_back(self.lines)
        self.status = "cancelled"

    def _need(self, *allowed):
        if self.status not in allowed:
            raise OrderError(f"ออเดอร์นี้ {self.status} อยู่ ต้องเป็น {' หรือ '.join(allowed)}")
