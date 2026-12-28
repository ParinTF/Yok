"""ข้อความบนหน้าสมาชิก"""

from members.birthday import age, gift_period, next_birthday

MONTHS = "ม.ค. ก.พ. มี.ค. เม.ย. พ.ค. มิ.ย. ก.ค. ส.ค. ก.ย. ต.ค. พ.ย. ธ.ค.".split()


def thai_date(day):
    return f"{day.day} {MONTHS[day.month - 1]} {day.year + 543}"


def member_page(name, born, today):
    lines = [
        f"{name} อายุ {age(born, today)} ปี",
        f"วันเกิดครั้งถัดไป {thai_date(next_birthday(born, today))}",
    ]
    if gift_period(born, today):
        lines.append("ใช้สิทธิ์วันเกิดได้ตอนนี้")
    return "\n".join(lines)
