"""ค่าแรงปกติ"""

from .shifts import paid, worked

NORMAL = 8 * 60


def daily_pay(start, end, hourly):
    """ค่าแรงของวันนั้นไม่รวมโอที เป็นสตางค์ hourly คือค่าแรงต่อชั่วโมง"""
    return paid(min(worked(start, end), NORMAL)) * hourly // 60
