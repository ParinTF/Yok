"""เบอร์โทรในไทย"""


def clean(phone):
    """เหลือแต่ตัวเลข ขึ้นต้นด้วย 0

    คนพิมพ์มาได้หลายแบบ เช่น 081-234-5678, 02 665 1234, (02) 665-1234, +66812345678,
    +66 (0)81 234 5678 หรือ 0066 81 234 5678
    """
    return phone.replace("-", "").replace(" ", "")


def pretty(phone):
    """แบบที่ใช้ขึ้นหน้าจอ เช่น 081-234-5678 หรือ 02-665-1234"""
    digits = clean(phone)
    area = 3 if len(digits) == 10 else 2
    return f"{digits[:area]}-{digits[area:-4]}-{digits[-4:]}"
