"""เขียนจำนวนเงินเป็นตัวหนังสือสำหรับพิมพ์ในใบเสร็จ

หลักสิบที่เป็น 2 อ่านว่า ยี่สิบ หลักสิบที่เป็น 1 อ่านว่า สิบ เฉยๆ
หลักหน่วยที่เป็น 1 และมีหลักอื่นนำหน้า อ่านว่า เอ็ด
"""

DIGITS = ("", "หนึ่ง", "สอง", "สาม", "สี่", "ห้า", "หก", "เจ็ด", "แปด", "เก้า")
PLACES = ("", "สิบ", "ร้อย", "พัน", "หมื่น", "แสน")


def baht(amount):
    """จำนวนเต็มบาท ตั้งแต่ 0 ถึง 999,999"""
    if amount == 0:
        return "ศูนย์บาทถ้วน"
    digits = [int(digit) for digit in str(amount)]
    words = ""
    for place, digit in zip(range(len(digits) - 1, -1, -1), digits):
        if place == 1 and digit == 1:
            words += "สิบ"
        elif place == 1 and digit == 2:
            words += "ยี่สิบ"
        elif place == 0 and digit == 1 and amount > 1:
            words += "เอ็ด"
        elif digit:
            words += DIGITS[digit] + PLACES[place]
    return words + "บาทถ้วน"
