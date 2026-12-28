"""แบ่งรายการสินค้าเป็นหน้า"""

PAGE_SIZE = 10


def page_count(total):
    """จำนวนหน้าทั้งหมด ถ้าไม่มีสินค้าเลยก็ยังมีหนึ่งหน้าไว้บอกว่าไม่มีของ"""
    return max(1, -(-total // PAGE_SIZE))


def page(items, number):
    """สินค้าในหน้าที่ number เริ่มนับจาก 1 เลขที่เกินไปได้หน้าสุดท้าย"""
    number = min(max(number, 1), page_count(len(items)))
    start = (number - 1) * PAGE_SIZE
    return items[start : start + PAGE_SIZE]
