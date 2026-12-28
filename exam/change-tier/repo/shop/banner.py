"""ข้อความใต้ตะกร้า"""

from .pricing import BULK_PERCENT, BULK_QTY


def nudge(qty):
    """ชวนซื้อเพิ่มให้ถึงส่วนลดขั้นถัดไป ถ้าได้ลดมากที่สุดอยู่แล้วไม่ต้องขึ้นอะไร"""
    if qty >= BULK_QTY:
        return ""
    return f"ซื้ออีก {BULK_QTY - qty} ชิ้น ลด {BULK_PERCENT}%"
