"""ค่าแรงของหนึ่งกะ"""

from payroll.shift import at_night, worked

REGULAR = 8 * 60  # นาทีต่อกะที่ได้ค่าแรงปกติ เกินจากนี้ได้ 1.5 เท่า
NIGHT_ALLOWANCE = 20  # บาทต่อชั่วโมงที่อยู่ระหว่าง 22:00 ถึง 06:00


def wage(start, end, per_hour):
    """บาท ปัดเป็นสตางค์ รวมค่าล่วงเวลากับค่ากะดึกแล้ว"""
    done = worked(start, end)
    extra = max(done - REGULAR, 0)
    pay = (done + extra * 0.5) * per_hour / 60
    return round(pay + at_night(start, end) * NIGHT_ALLOWANCE / 60, 2)
