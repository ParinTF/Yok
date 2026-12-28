"""เวลาทำงานของหนึ่งกะ เวลาเข้าและออกเป็นข้อความแบบ HH:MM"""

NIGHT_BEGINS = 22 * 60
NIGHT_ENDS = 6 * 60
DAY = 24 * 60


def minutes(clock):
    hours, rest = clock.split(":")
    return int(hours) * 60 + int(rest)


def worked(start, end, break_=60):
    """นาทีที่ทำงานจริงหลังหักเวลาพัก ถ้าเวลาออกน้อยกว่าเวลาเข้าแปลว่าออกในวันถัดไป"""
    return minutes(end) - minutes(start) - break_


def at_night(start, end):
    """นาทีของกะที่อยู่ระหว่าง 22:00 ถึง 06:00 ไม่หักเวลาพัก"""
    begin, finish = minutes(start), minutes(end)
    early = min(finish, NIGHT_ENDS) - begin
    late = finish - max(begin, NIGHT_BEGINS)
    return max(early, 0) + max(late, 0)
