"""ราคาขายส่ง"""

BULK_QTY = 10
BULK_PERCENT = 10


def percent_off(qty):
    """ลดกี่เปอร์เซ็นต์เมื่อซื้อเท่านี้"""
    return BULK_PERCENT if qty >= BULK_QTY else 0


def price(unit, qty):
    """ยอดเป็นบาทหลังหักส่วนลด ปัดเศษสตางค์ทิ้ง"""
    return unit * qty * (100 - percent_off(qty)) // 100
