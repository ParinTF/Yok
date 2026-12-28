"""สมุดรายชื่อพนักงาน แบ่งเป็นกลุ่มตามพยัญชนะต้น"""

from staff.thai import LEADING_VOWELS, sort_key


def initial(name):
    """พยัญชนะต้นของชื่อ"""
    return next(letter for letter in name if letter not in LEADING_VOWELS)


def directory(names):
    """[(พยัญชนะต้น, [ชื่อในกลุ่มนั้น])] เรียงทั้งกลุ่มและชื่อในกลุ่ม"""
    groups = {}
    for name in sorted(names, key=sort_key):
        groups.setdefault(initial(name), []).append(name)
    return list(groups.items())
