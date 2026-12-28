"""นำเข้าสต็อกจากไฟล์ CSV ที่บันทึกจาก Excel

หัวตารางคือ name,amount,price ตัวเลขมีจุลภาคคั่นหลักพันได้ตามที่ Excel แสดง
คนนำเข้าต้องรู้ทุกแถวที่ไม่ได้เข้าไป แถวที่อ่านไม่ได้จึงต้องอยู่ใน problems ห้ามข้ามเงียบๆ
"""

import csv
import io
from dataclasses import dataclass, field

from . import numbers


@dataclass
class Imported:
    items: dict = field(default_factory=dict)  # ชื่อ -> (จำนวน, ราคา)
    problems: list = field(default_factory=list)  # เลขบรรทัดในไฟล์ของแถวที่อ่านไม่ได้ หัวตารางคือบรรทัด 1


def read(text):
    result = Imported()
    rows = csv.DictReader(io.StringIO(text))
    for row in rows:
        try:
            result.items[row["name"]] = numbers.amount(row["amount"]), numbers.price(row["price"])
        except ValueError:
            result.problems.append(rows.line_num)
    return result
