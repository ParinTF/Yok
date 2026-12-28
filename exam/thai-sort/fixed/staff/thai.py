"""ลำดับคำภาษาไทยแบบพจนานุกรม"""

import re

LEADING_VOWELS = "เแโใไ"  # สระที่เขียนไว้หน้าพยัญชนะ
TONES = "่้๊๋"


def sort_key(word):
    """ใช้กับ sorted(words, key=sort_key)

    ดูพยัญชนะก่อนสระที่เขียนไว้หน้ามัน ทั้งต้นคำและกลางคำ วรรณยุกต์ไม่มีผลต่อลำดับ
    เว้นแต่ที่เหลือเหมือนกันทุกตัว คำที่ไม่มีวรรณยุกต์จึงมาก่อน
    """
    plain = re.sub(f"[{TONES}]", "", word)
    return re.sub(f"([{LEADING_VOWELS}])(.)", r"\2\1", plain), word
