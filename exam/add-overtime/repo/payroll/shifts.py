"""เวลาเข้าออกงาน

ทั้งระบบเก็บเวลาเป็นนาทีนับจากเที่ยงคืน เช่น 08:30 คือ 510 และเก็บเงินเป็นสตางค์
"""

BREAK = 60
LONG = 5 * 60


def worked(start, end):
    """ทำงานจริงกี่นาที ถ้า end น้อยกว่า start คือออกของวันถัดไป ทำเกิน 5 ชั่วโมงหักพัก 1 ชั่วโมง"""
    minutes = end - start if end >= start else end + 24 * 60 - start
    return minutes - BREAK if minutes > LONG else minutes


def paid(minutes):
    """นาทีที่คิดเงินให้ ทุกเวลาที่เอาไปคูณค่าแรงต้องปัดลงเป็นช่วงละ 15 นาทีด้วยฟังก์ชันนี้ก่อน"""
    return minutes // 15 * 15
