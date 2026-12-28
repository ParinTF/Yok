"""อ่านวันที่จากไฟล์ที่ลูกค้าส่งมา"""

from datetime import date

BUDDHIST = 543


def parse_date(text):
    """อ่าน วว/ดด/ปปปป ปีที่มากกว่า 2400 คือ พ.ศ. นอกนั้นคือ ค.ศ. วันที่ไม่มีจริงให้ ValueError"""
    day, month, year = (int(part) for part in text.strip().split("/"))
    return date(year - BUDDHIST if year > 2400 else year, month, day)
