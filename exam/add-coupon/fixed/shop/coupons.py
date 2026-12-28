"""คูปองส่วนลด"""

from decimal import Decimal

from .money import baht


class CouponError(Exception):
    """ใช้คูปองนี้ไม่ได้"""


def pay(total, code):
    """ยอดที่ต้องจ่ายหลังใช้คูปอง"""
    code = code.strip().upper()
    if code == "NEW50":
        if total < 300:
            raise CouponError("NEW50 ใช้ได้เมื่อยอดตั้งแต่ 300 บาท")
        return baht(total - 50)
    if code == "VIP10":
        return baht(total - min(total * Decimal("0.1"), Decimal(200)))
    raise CouponError(f"ไม่มีคูปอง {code}")
