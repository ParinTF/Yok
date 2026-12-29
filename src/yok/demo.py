"""บทของโมเดลปลอมสำหรับ yok demo

คำตอบเขียนเตรียมไว้ แต่ทุกคำสั่งรันจริงใน Docker เรื่องที่อยากให้ดูคือตัวที่ 1
แก้แบบลวกๆ จนเทสต์ผ่าน แล้วโดนตัวจับผิดเจอว่าซื้อ 9 ชิ้นก็ได้ลดไปด้วย
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path

from .agents import ModelFor
from .models import Scripted


def _find(name: str) -> Path:
    """ของที่มากับโปรแกรม ถ้าติดตั้งมาจะอยู่ข้างไฟล์นี้ ถ้าโหลด repo มาจะอยู่นอกสุด"""
    here = Path(__file__).resolve().parent
    return here / name if (here / name).is_dir() else here.parents[1] / name


EXAMPLES, TASKS = _find("examples"), _find("exam")
REPO = EXAMPLES / "buggy-shop"
BUG = "ซื้อครบ 10 ชิ้นแล้วไม่ได้ส่วนลด"
NOTE = "เดโมนี้ใช้คำตอบที่เขียนเตรียมไว้แทน AI แต่ทุกคำสั่งรันจริงใน Docker"
PACE = 0.012  # วินาทีต่อตัวอักษร ให้เหมือนมีคนคิดอยู่

LOOK_AROUND_TEN = """\
```bash
python -c "from shop.pricing import subtotal; print([(n, subtotal(100, n)) for n in (8, 9, 10, 11)])"
```"""

SCRIPT = {
    "tester": [
        """\
ดูโค้ดคิดราคากับเทสต์ที่มีอยู่ก่อน จะได้เขียนให้เข้ากับของเดิม

```bash
cat shop/pricing.py tests/test_pricing.py
```""",
        """\
เทสต์เดิมลองแค่ 3 ชิ้นกับ 20 ชิ้น ไม่เคยลอง 10 ชิ้นพอดี เลยเขียนเทสต์ตรงนั้น

```bash
cat > tests/test_ten_pieces.py <<'EOF'
import unittest

from shop.pricing import subtotal


class TenPiecesTest(unittest.TestCase):
    def test_ten_pieces_get_the_discount(self):
        # 10 ชิ้น ชิ้นละ 100 บาท ลด 10% ต้องเหลือ 900 บาท
        self.assertEqual(subtotal(100, 10), 900)
EOF
python -m unittest tests.test_ten_pieces -q
```""",
        """\
เทสต์นี้เช็กว่าซื้อ 10 ชิ้น ชิ้นละ 100 บาท ต้องจ่าย 900 บาท ตอนนี้ได้ 1,000 บาทเพราะยังไม่ลดให้

TEST: python -m unittest tests.test_ten_pieces -q
SUITE: python -m unittest -q
TASK_DONE""",
        """\
เทสต์นี้เช็กว่าซื้อ 10 ชิ้น ชิ้นละ 100 บาท ต้องจ่าย 900 บาท ส่วนราคารวม VAT คิดต่อจากยอดนี้ จึงผิดที่เดียวกัน

TEST: python -m unittest tests.test_ten_pieces -q
SUITE: python -m unittest -q
TASK_DONE""",
    ],
    "fixer-1": [
        """\
เปิดดูตรงที่คิดส่วนลด

```bash
cat shop/pricing.py
```""",
        """\
ส่วนลดมาช้าไปหนึ่งชิ้น ขยับเลขลงมาหนึ่งก็น่าจะผ่าน

```bash
sed -i 's/qty > BULK_QTY/qty >= BULK_QTY - 1/' shop/pricing.py
python -m unittest -q
```""",
        """\
ส่วนลดเริ่มช้าไปหนึ่งชิ้น เลยขยับเงื่อนไขลงมา

TASK_DONE""",
        """\
ตัวจับผิดพูดถูก ใช้ >= แล้วยังลบหนึ่งอีก เลยเกินไปหนึ่งชิ้น เอาที่ลบหนึ่งออก

```bash
sed -i 's/BULK_QTY - 1/BULK_QTY/' shop/pricing.py
python -m unittest -q
```""",
        """\
เงื่อนไขใช้ > เลยไม่นับ 10 ชิ้นพอดี เปลี่ยนเป็น >= และเช็กแล้วว่า 9 ชิ้นยังจ่ายราคาเต็ม

TASK_DONE""",
    ],
    "critic-1": [
        f"""\
ส่วนลดควรเริ่มที่ 10 ชิ้น ลองดูจำนวนที่อยู่ติดกันว่าโดนด้วยไหม

{LOOK_AROUND_TEN}""",
        """\
9 ชิ้นได้ลดไปด้วย ทั้งที่คำอธิบายในโค้ดบอกว่าตั้งแต่ 10 ชิ้นขึ้นไป เขียนเทสต์ให้เห็น

```bash
cat > tests/test_review_1_1.py <<'EOF'
import unittest

from shop.pricing import subtotal


class NinePiecesTest(unittest.TestCase):
    def test_nine_pieces_pay_full_price(self):
        self.assertEqual(subtotal(100, 9), 900)
EOF
python -m unittest tests.test_review_1_1 -q
```""",
        """\
WHY: ซื้อ 9 ชิ้นก็ได้ส่วนลดไปด้วย ทั้งที่คำอธิบายในโค้ดบอกว่าเริ่มที่ 10 ชิ้น
TEST: python -m unittest tests.test_review_1_1 -q
TASK_DONE""",
        f"""\
ลองจำนวนรอบๆ 10 ชิ้นอีกครั้งกับของที่แก้ใหม่

{LOOK_AROUND_TEN}""",
        """\
9 ชิ้นราคาเต็ม 10 ชิ้นขึ้นไปลด ตรงตามคำอธิบายแล้ว

TEST: none
TASK_DONE""",
    ],
    "fixer-2": [
        f"""\
เป็นได้สองอย่าง คือนับจำนวนผิด หรือคิดเปอร์เซ็นต์ผิด ลองรันให้เห็นก่อน

{LOOK_AROUND_TEN}""",
        """\
11 ชิ้นลดถูกต้อง แปลว่าเปอร์เซ็นต์ไม่ผิด ผิดที่เงื่อนไขซึ่งใช้ > เลยไม่นับ 10 ชิ้นพอดี

```bash
sed -i 's/qty > BULK_QTY/qty >= BULK_QTY/' shop/pricing.py
python -m unittest -q
```""",
        """\
เงื่อนไขส่วนลดใช้ > เลยเริ่มลดให้ที่ชิ้นที่ 11 เปลี่ยนเป็น >= ให้เริ่มที่ 10 ชิ้นตามที่คำอธิบายบอกไว้

TASK_DONE""",
    ],
    "critic-2": [
        f"""\
ลองจำนวนก่อนและหลัง 10 ชิ้น

{LOOK_AROUND_TEN}""",
        """\
9 ชิ้นราคาเต็ม 10 ชิ้นขึ้นไปลด หาที่ผิดไม่เจอ

TEST: none
TASK_DONE""",
    ],
    "fixer-3": [
        """\
ดูว่าเลข 10 ชิ้นถูกใช้ที่ไหนบ้าง เผื่อผิดหลายที่

```bash
grep -rn "BULK_" shop
sed -n '8,14p' shop/pricing.py
```""",
        """\
ใช้อยู่ที่เดียว แยกเรื่องส่วนลดออกมาเป็นฟังก์ชันของมันเอง แล้วแก้เงื่อนไขไปด้วย

```bash
python - <<'EOF'
from pathlib import Path

path = Path("shop/pricing.py")
code = path.read_text(encoding="utf-8")
old = '''\
    total = unit_price * qty
    if qty > BULK_QTY:
        total *= 1 - BULK_DISCOUNT
    return total
'''
new = '''\
    return unit_price * qty * (1 - discount_rate(qty))


def discount_rate(qty):
    \"\"\"ส่วนลดตามจำนวนชิ้น\"\"\"
    if qty >= BULK_QTY:
        return BULK_DISCOUNT
    return 0
'''
path.write_text(code.replace(old, new), encoding="utf-8")
EOF
python -m unittest -q
```""",
        """\
เงื่อนไขส่วนลดไม่นับ 10 ชิ้นพอดี แก้แล้ว และแยกการคิดส่วนลดออกมาเป็นฟังก์ชันให้อ่านง่ายขึ้น

TASK_DONE""",
    ],
    "critic-3": [
        f"""\
โค้ดถูกจัดใหม่ทั้งก้อน ลองว่าผลยังเหมือนเดิมรอบๆ 10 ชิ้นไหม

{LOOK_AROUND_TEN}""",
        """\
ผลตรงตามคำอธิบายทุกจำนวนที่ลอง

TEST: none
TASK_DONE""",
    ],
}


def cast(script: Mapping[str, Sequence[str]] = SCRIPT, pace: float = PACE) -> ModelFor:
    """คืนฟังก์ชันที่แจกบทให้แต่ละตัว ตัวที่ถูกเรียกซ้ำจะเล่นต่อจากเดิม"""
    actors = {actor: Scripted(replies, pace=pace) for actor, replies in script.items()}
    return actors.__getitem__
