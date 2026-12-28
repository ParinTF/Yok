"""วันเกิดของสมาชิก ทุกวันที่เป็น datetime.date"""

import datetime


def birthday_in(year, born):
    """วันเกิดในปีนั้น คนเกิด 29 ก.พ. ให้ถือวันที่ 28 ก.พ. ในปีที่ไม่มีวันที่ 29"""
    try:
        return born.replace(year=year)
    except ValueError:
        return datetime.date(year, 2, 28)


def next_birthday(born, today):
    """วันเกิดครั้งถัดไป ถ้าวันนี้เป็นวันเกิดก็คือวันนี้"""
    this_year = birthday_in(today.year, born)
    return this_year if this_year >= today else birthday_in(today.year + 1, born)


def age(born, today):
    """อายุเต็มปี เพิ่มขึ้นในวันเกิด"""
    return today.year - born.year - (today < birthday_in(today.year, born))


def gift_period(born, today):
    """ใช้สิทธิ์วันเกิดได้ตั้งแต่ 7 วันก่อนถึง 7 วันหลังวันเกิด"""
    week = datetime.timedelta(days=7)
    near = (birthday_in(today.year + shift, born) for shift in (-1, 0, 1))
    return any(day - week <= today <= day + week for day in near)
