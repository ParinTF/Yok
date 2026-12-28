"""เวลาทำงานของหนึ่งกะ เวลาเข้าและออกเป็นข้อความแบบ HH:MM"""

NIGHT_BEGINS = 22 * 60
NIGHT_ENDS = 6 * 60
DAY = 24 * 60


def minutes(clock):
    hours, rest = clock.split(":")
    return int(hours) * 60 + int(rest)


def span(start, end):
    begin, finish = minutes(start), minutes(end)
    return begin, finish + DAY if finish < begin else finish


def worked(start, end, break_=60):
    """นาทีที่ทำงานจริงหลังหักเวลาพัก ถ้าเวลาออกน้อยกว่าเวลาเข้าแปลว่าออกในวันถัดไป"""
    begin, finish = span(start, end)
    return finish - begin - break_


def at_night(start, end):
    """นาทีของกะที่อยู่ระหว่าง 22:00 ถึง 06:00 ไม่หักเวลาพัก"""
    begin, finish = span(start, end)
    nights = ((0, NIGHT_ENDS), (NIGHT_BEGINS, DAY + NIGHT_ENDS), (DAY + NIGHT_BEGINS, 2 * DAY))
    return sum(max(min(finish, last) - max(begin, first), 0) for first, last in nights)
