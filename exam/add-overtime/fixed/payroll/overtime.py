"""ค่าโอที"""

from .shifts import paid, worked
from .wages import NORMAL


def overtime_pay(start, end, hourly, holiday=False):
    """ค่าโอทีเป็นสตางค์ ส่วนที่เกิน 8 ชั่วโมงได้ 1.5 เท่า วันหยุดได้ 3 เท่า"""
    extra = paid(max(0, worked(start, end) - NORMAL))
    return extra * hourly * (6 if holiday else 3) // 120
