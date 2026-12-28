"""สินค้าทั้งร้าน อ่านจากไฟล์ CSV ที่มีบาร์โค้ดกับชื่อ"""

import csv
import io


class Products:
    def __init__(self, text):
        self._names = {}
        for code, name in csv.reader(io.StringIO(text)):
            self._names[_clean(code)] = name.strip()

    def find(self, scanned):
        """ชื่อสินค้าจากบาร์โค้ดที่ยิงได้ หรือ None ถ้าไม่มี"""
        return self._names.get(scanned)

    def labels(self):
        """ป้ายติดชั้นวาง เรียงตามชื่อ เอาไปพิมพ์เป็นบาร์โค้ดได้เลย"""
        return sorted((name, code) for code, name in self._names.items())


def _clean(code):
    return str(int(code))
