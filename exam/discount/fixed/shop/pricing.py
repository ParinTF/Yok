"""คิดราคาสินค้า"""

VAT_RATE = 0.07
BULK_QTY = 10
BULK_DISCOUNT = 0.10


def subtotal(unit_price, qty):
    """ราคารวมก่อน VAT ซื้อตั้งแต่ 10 ชิ้นขึ้นไปลด 10%"""
    total = unit_price * qty
    if qty >= BULK_QTY:
        total *= 1 - BULK_DISCOUNT
    return total


def total_with_vat(unit_price, qty):
    """ราคาสุทธิรวม VAT ปัดเป็นสตางค์"""
    return round(subtotal(unit_price, qty) * (1 + VAT_RATE), 2)
