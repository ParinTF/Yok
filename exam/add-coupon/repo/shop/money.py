"""เงินเป็นบาท เก็บด้วย Decimal ห้ามใช้ float"""

from decimal import ROUND_HALF_UP, Decimal


def baht(value):
    """ปัดเป็นสองตำแหน่ง ทุกยอดที่ส่งออกไปให้คนอื่นใช้ต้องผ่านฟังก์ชันนี้"""
    return Decimal(value).quantize(Decimal("0.01"), ROUND_HALF_UP)
