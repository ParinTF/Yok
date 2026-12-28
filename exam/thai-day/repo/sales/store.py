"""รายการขาย เก็บเวลาเป็น UTC เสมอ ทุกที่ที่เอาเวลาไปโชว์หรือรวมยอดให้ร้านดูต้องเป็นเวลาไทย"""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

THAI = timezone(timedelta(hours=7))


@dataclass(frozen=True)
class Sale:
    at: datetime  # UTC
    baht: int


def sell(baht, now):
    """บันทึกการขาย now เป็นโซนเวลาไหนก็ได้"""
    return Sale(now.astimezone(timezone.utc), baht)
