"""อ่านตัวเลขที่คนพิมพ์มา"""

from decimal import Decimal, InvalidOperation


def amount(text):
    """จำนวนชิ้น เป็นจำนวนเต็มที่ไม่ติดลบ อย่างอื่นเป็น ValueError"""
    value = int(text.strip())
    if value < 0:
        raise ValueError(f"จำนวนติดลบ: {text}")
    return value


def price(text):
    """ราคาเป็นบาท ไม่ติดลบ อย่างอื่นเป็น ValueError"""
    try:
        value = Decimal(text.strip())
    except InvalidOperation:
        raise ValueError(f"ราคาไม่ถูกต้อง: {text}") from None
    if value < 0:
        raise ValueError(f"ราคาติดลบ: {text}")
    return value
