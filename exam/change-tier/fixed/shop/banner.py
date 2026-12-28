"""ข้อความใต้ตะกร้า"""

from .pricing import TIERS


def nudge(qty):
    """ชวนซื้อเพิ่มให้ถึงส่วนลดขั้นถัดไป ถ้าได้ลดมากที่สุดอยู่แล้วไม่ต้องขึ้นอะไร"""
    for least, percent in TIERS:
        if qty < least:
            return f"ซื้ออีก {least - qty} ชิ้น ลด {percent}%"
    return ""
