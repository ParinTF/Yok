"""ราคาขายส่ง"""

TIERS = ((10, 10), (20, 20))  # ซื้อตั้งแต่กี่ชิ้น ลดกี่เปอร์เซ็นต์ น้อยไปมาก


def percent_off(qty):
    """ลดกี่เปอร์เซ็นต์เมื่อซื้อเท่านี้"""
    return max((percent for least, percent in TIERS if qty >= least), default=0)


def price(unit, qty):
    """ยอดเป็นบาทหลังหักส่วนลด ปัดเศษสตางค์ทิ้ง"""
    return unit * qty * (100 - percent_off(qty)) // 100
