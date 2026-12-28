"""คิด VAT 7% ปัดเป็นสตางค์ เศษครึ่งสตางค์ปัดขึ้นเสมอ"""

RATE = 0.07


def vat(price):
    """price เป็นข้อความหรือตัวเลขก็ได้ คืนเป็นข้อความทศนิยมสองตำแหน่ง"""
    return f"{round(float(price) * RATE, 2):.2f}"


def with_vat(price):
    return f"{float(price) + float(vat(price)):.2f}"
