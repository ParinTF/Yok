"""เลขบนหน้าปัดมิเตอร์"""

WATER_DIGITS = 4
POWER_DIGITS = 5


def used(before, after, digits):
    """ใช้ไปกี่หน่วย พอครบทุกหลักหน้าปัดจะวนกลับไปเริ่มที่ 0"""
    return (after - before) % 10**digits


def show(number, digits):
    """แบบที่พิมพ์ในบิล เช่น 0042"""
    return str(number).zfill(digits)
