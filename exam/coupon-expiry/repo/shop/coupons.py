"""คูปองของร้าน"""

from dataclasses import dataclass
from datetime import date, datetime, time


@dataclass(frozen=True)
class Coupon:
    code: str
    last_day: date  # ใช้ได้ตลอดทั้งวันนี้ พอขึ้นวันใหม่ถึงจะหมดอายุ


def usable(coupon, now):
    """คูปองนี้ยังใช้ได้ไหม now คือวันเวลาตอนที่ลูกค้าเอามาใช้"""
    return now <= datetime.combine(coupon.last_day, time.min)
