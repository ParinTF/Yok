"""คำสั่ง apply_patch ที่โมเดลตระกูล GPT ชอบเรียกใช้"""

import subprocess
import sys

import pytest

from yok import apply_patch

PRICING = """def subtotal(price, quantity):
    total = price * quantity
    if quantity > 10:
        total *= 0.9
    return total


def shipping(total):
    if total > 10:
        return 0
    return 50
"""


@pytest.fixture
def shop(tmp_path, monkeypatch):
    (tmp_path / "pricing.py").write_text(PRICING, encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    return tmp_path


def run(patch, *args):
    command = [sys.executable, apply_patch.__file__, *args]
    done = subprocess.run(command, input=patch.encode(), capture_output=True)
    return done.returncode, (done.stdout + done.stderr).decode().replace("\r\n", "\n")


def patch(body):
    return f"*** Begin Patch\n{body}\n*** End Patch\n"


def test_changes_several_files_at_once(shop):
    (shop / "old.py").write_text("x = 1\n")
    code, output = run(
        patch("""*** Update File: pricing.py
@@ def subtotal(price, quantity):
     total = price * quantity
-    if quantity > 10:
+    if quantity >= 10:
         total *= 0.9
@@ def shipping(total):
-    if total > 10:
+    if total > 500:
*** Add File: docs/new.md
+# ส่วนลด
+
+ครบ 10 ชิ้น
*** Delete File: old.py""")
    )
    assert (code, output) == (0, "wrote pricing.py\nwrote docs/new.md\ndeleted old.py\n")
    expected = PRICING.replace("quantity > 10", "quantity >= 10").replace(
        "total > 10", "total > 500"
    )
    assert (shop / "pricing.py").read_text("utf-8") == expected
    assert (shop / "docs/new.md").read_text("utf-8") == "# ส่วนลด\n\nครบ 10 ชิ้น\n"
    assert not (shop / "old.py").exists()


@pytest.mark.parametrize(
    "body",
    [
        "@@\n-  if total > 10:\n+    if total >= 10:",  # ย่อหน้าไม่ตรงกับในไฟล์
        "@@ -8,4 +8,4 @@ def shipping(total):\n-    if total > 10:\n+    if total >= 10:\n",
        "def shipping(total):\n-    if total > 10:\n+    if total >= 10:\n\n",  # ลืมเว้นวรรคนำหน้า
    ],
)
def test_forgives_small_slips(shop, body):
    assert run(patch(f"*** Update File: pricing.py\n{body}"))[0] == 0
    assert (shop / "pricing.py").read_text("utf-8") == PRICING.replace("total > 10", "total >= 10")


def test_adds_lines_after_the_place_that_was_named(shop):
    body = """*** Update File: pricing.py
*** Move to: price.py
@@ def shipping(total):
+    # บาท
@@
+END = 1"""
    assert run("", patch(body))[0] == 0  # ส่งมาเป็นตัวเลือกของคำสั่งก็ได้
    expected = PRICING.replace("def shipping(total):\n", "def shipping(total):\n    # บาท\n")
    assert (shop / "price.py").read_text("utf-8") == expected + "END = 1\n"
    assert not (shop / "pricing.py").exists()


def test_every_other_byte_stays_the_same(shop):
    # ไฟล์จาก Visual Studio มีเครื่องหมายนำหน้าและขึ้นบรรทัดแบบ Windows ส่วนบางไฟล์ยังเป็น TIS-620
    before = b"\xef\xbb\xbfusing System;\r\n// " + "ราคา".encode("cp874") + b"\r\nvar a = 1;"
    (shop / "a.cs").write_bytes(before)
    assert run(patch("*** Update File: a.cs\n using System;\n@@\n-var a = 1;\n+var a = 2;"))[0] == 0
    assert (shop / "a.cs").read_bytes() == before.replace(b"a = 1", b"a = 2")


@pytest.mark.parametrize(
    ("body", "reason"),
    [
        ("", "expected a line such as `*** Update File"),
        ("*** Update File: gone.py\n-x\n+y", "there is no file gone.py"),
        ("*** Delete File: pricing.py\n*** Update File: gone.py\n-x", "there is no file gone.py"),
        ("*** Update File: pricing.py\n-nothing like this\n+y", "not in pricing.py:\nnothing like"),
        ("*** Update File: pricing.py\n-    if qty > 10:", "Line 3 of the file is now:\n    if qu"),
    ],
)
def test_says_why_and_leaves_every_file_alone(shop, body, reason):
    code, output = run(patch(body))
    assert code == 1 and output.startswith("apply_patch changed nothing: ") and reason in output
    assert (shop / "pricing.py").read_text("utf-8") == PRICING
