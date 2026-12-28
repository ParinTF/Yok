"""บิลรายเดือนของห้องเช่า"""

from dorm.meter import POWER_DIGITS, WATER_DIGITS, show

WATER_RATE = 18
WATER_MINIMUM = 100
POWER_RATE = 8


def power_cost(before, after):
    return (after - before) * POWER_RATE


def water_cost(before, after):
    return max((after - before) * WATER_RATE, WATER_MINIMUM)


def bill(rent, power, water):
    """power กับ water คือ (เลขเดือนก่อน, เลขเดือนนี้) คืนบรรทัดที่พิมพ์กับยอดรวม"""
    power_paid, water_paid = power_cost(*power), water_cost(*water)
    power_shown = "-".join(show(number, POWER_DIGITS) for number in power)
    water_shown = "-".join(show(number, WATER_DIGITS) for number in water)
    lines = [
        f"ค่าห้อง {rent:,}",
        f"ค่าไฟ {power_shown} {power_paid:,}",
        f"ค่าน้ำ {water_shown} {water_paid:,}",
    ]
    return lines, rent + power_paid + water_paid
