"""ข้อความเตือนลูกค้าก่อนคูปองหมดอายุ"""

from .coupons import usable


def ending_soon(coupons, now, days=3):
    """คูปองที่ยังใช้ได้ และวันสุดท้ายอยู่ห่างจากวันนี้ไม่เกิน days วัน เรียงตามวันที่หมดก่อน"""
    found = [
        coupon
        for coupon in coupons
        if usable(coupon, now) and (coupon.last_day - now.date()).days <= days
    ]
    return sorted(found, key=lambda coupon: coupon.last_day)
