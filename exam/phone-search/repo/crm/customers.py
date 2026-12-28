"""สมุดรายชื่อลูกค้า"""

from crm.phone import clean, pretty


class Duplicate(Exception):
    """มีลูกค้าใช้เบอร์นี้อยู่แล้ว"""


class Customers:
    def __init__(self):
        self._by_phone = {}

    def add(self, name, phone):
        """เบอร์หนึ่งมีเจ้าของได้คนเดียว ไม่ว่าจะพิมพ์มาแบบไหน"""
        if self.find(phone):
            raise Duplicate(pretty(phone))
        self._by_phone[clean(phone)] = name

    def find(self, phone):
        """ชื่อเจ้าของเบอร์ หรือ None ถ้าไม่มี"""
        return self._by_phone.get(clean(phone))

    def lines(self):
        """รายชื่อสำหรับพิมพ์ เรียงตามชื่อ"""
        people = sorted((name, phone) for phone, name in self._by_phone.items())
        return [f"{name} {pretty(phone)}" for name, phone in people]
