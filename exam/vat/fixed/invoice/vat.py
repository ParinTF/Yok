"""คิด VAT 7% ปัดเป็นสตางค์ เศษครึ่งสตางค์ปัดขึ้นเสมอ"""

from decimal import ROUND_HALF_UP, Decimal

RATE = Decimal("0.07")
SATANG = Decimal("0.01")


def vat(price):
    """price เป็นข้อความหรือตัวเลขก็ได้ คืนเป็นข้อความทศนิยมสองตำแหน่ง"""
    return str((Decimal(str(price)) * RATE).quantize(SATANG, ROUND_HALF_UP))


def with_vat(price):
    return str((Decimal(str(price)) + Decimal(vat(price))).quantize(SATANG))
