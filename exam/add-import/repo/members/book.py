"""สมุดสมาชิกของร้าน หนึ่งเบอร์คือหนึ่งคน"""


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

    def find(self, phone):
        """ชื่อของเจ้าของเบอร์ None ถ้าไม่ใช่สมาชิก"""
        return self._names.get(clean(phone))

    def __len__(self):
        return len(self._names)
