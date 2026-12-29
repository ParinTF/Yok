"""ข้อความเตือนลูกค้าก่อนคูปองหมดอายุ"""

from datetime import datetime, time, timedelta


def ending_soon(coupons, now, days=3):
    """คูปองที่ยังใช้ได้ และวันสุดท้ายอยู่ห่างจากวันนี้ไม่เกิน days วัน เรียงตามวันที่หมดก่อน"""
    found = []
    for coupon in coupons:
        left = datetime.combine(coupon.last_day, time.min) - now
        if timedelta(0) <= left <= timedelta(days=days):
            found.append(coupon)
    return sorted(found, key=lambda coupon: coupon.last_day)
