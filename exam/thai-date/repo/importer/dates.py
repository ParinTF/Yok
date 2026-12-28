"""อ่านวันที่จากไฟล์ที่ลูกค้าส่งมา"""

from datetime import datetime

BUDDHIST = 543


def parse_date(text):
    """อ่าน วว/ดด/ปปปป ปีที่มากกว่า 2400 คือ พ.ศ. นอกนั้นคือ ค.ศ. วันที่ไม่มีจริงให้ ValueError"""
    value = datetime.strptime(text.strip(), "%d/%m/%Y").date()
    if value.year > 2400:
        value = value.replace(year=value.year - BUDDHIST)
    return value
