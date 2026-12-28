"""เลขบนหน้าปัดมิเตอร์"""

WATER_DIGITS = 4
POWER_DIGITS = 5


def show(number, digits):
    """แบบที่พิมพ์ในบิล เช่น 0042"""
    return str(number).zfill(digits)
