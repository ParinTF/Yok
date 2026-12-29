"""สมุดสมาชิกของร้าน หนึ่งเบอร์คือหนึ่งคน"""

import csv
import io


def clean(phone):
    """เบอร์ที่พิมพ์มีขีดหรือเว้นวรรคกับที่พิมพ์ติดกันคือเบอร์เดียวกัน เก็บและเทียบแบบติดกันเสมอ"""
    return phone.replace("-", "").replace(" ", "")


class Book:
    def __init__(self):
        self._names = {}

    def add(self, name, phone):
        """เพิ่มสมาชิกหนึ่งคน"""
        phone = clean(phone)
        if phone in self._names:
            raise KeyError(f"เบอร์ {phone} มีอยู่แล้ว")
        self._names[phone] = name.strip()

    def load(self, text):
        """เพิ่มสมาชิกจาก CSV ที่มีหัวตาราง name,phone คืนจำนวนคนที่เพิ่ม ถ้ามีบรรทัดเสียจะไม่เพิ่มใครเลย"""
        found = {}
        rows = csv.DictReader(io.StringIO(text))
        for row in rows:
            name, phone = (row.get("name") or "").strip(), clean(row.get("phone") or "")
            if not name or not phone:
                raise ValueError(f"บรรทัดที่ {rows.line_num} ไม่มีชื่อหรือไม่มีเบอร์")
            if phone not in self._names:
                found.setdefault(phone, name)
        self._names |= found
        return len(found)

    def find(self, phone):
        """ชื่อของเจ้าของเบอร์ None ถ้าไม่ใช่สมาชิก"""
        return self._names.get(clean(phone))

    def __len__(self):
        return len(self._names)
