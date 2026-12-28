"""คำสั่ง apply_patch ในคอนเทนเนอร์

โมเดลตระกูล GPT ถูกฝึกให้แก้ไฟล์ด้วยคำสั่งนี้ และเรียกใช้เองแม้ไม่มีใครบอกว่ามี

apply_patch <<'PATCH'
*** Begin Patch
*** Update File: shop/pricing.py
@@ def subtotal(price, quantity):
-    if quantity > 10:
+    if quantity >= 10:
*** End Patch
PATCH
"""

from __future__ import annotations

import difflib
import re
import sys
from pathlib import Path

FILE = re.compile(r"^\*\*\* (Add|Update|Delete) File: (.+)$", re.M)
# ไฟล์ภาษาไทยเก่าๆ อาจไม่ใช่ UTF-8 อ่านและเขียนแบบนี้แล้วส่วนที่ไม่ได้แก้ยังเหมือนเดิมทุก byte
ENCODING = ("utf-8", "surrogateescape")


class PatchError(Exception):
    pass


def plan(text: str) -> dict[Path, str | None]:
    """เนื้อหาใหม่ของแต่ละไฟล์ None คือลบ คิดให้ครบก่อนเขียน จะได้ไม่มีอะไรถูกแก้ค้างไว้ครึ่งเดียว"""
    _, *parts = FILE.split(text)
    if not parts:
        raise PatchError("expected a line such as `*** Update File: path/to/file`")
    files: dict[Path, str | None] = {}
    for kind, name, body in zip(parts[::3], parts[1::3], parts[2::3]):
        path = Path(name.strip())
        rows = [row for row in body.split("\n")[1:] if not row.startswith("*** End")]
        if kind == "Add":
            files[path] = "".join(row[1:] + "\n" for row in rows if row)
            continue
        before = files.get(path)
        if before is None:
            if not path.is_file():
                raise PatchError(f"there is no file {path}")
            before = path.read_bytes().decode(*ENCODING)
        files[path] = None
        if kind == "Update":
            moved = rows and rows[0].startswith("*** Move to: ")
            target = Path(rows.pop(0).partition(": ")[2].strip()) if moved else path
            files[target] = _update(path, before.split("\n"), rows)
    return files


def _update(path: Path, lines: list[str], rows: list[str]) -> str:
    here = 0
    for header, changes in _hunks(rows):
        found = _find(lines, [header], here) if header else None
        if found is not None:
            here = found + 1
        old = [row[1:] for row in changes if row[:1] != "+"]
        if old:
            start = _find(lines, old, max(here - 1, 0))
            if start is None:
                raise PatchError(_lost(path, lines, old))
        else:  # มีแต่ของเพิ่ม ใส่ต่อจากบรรทัดที่ @@ บอก ถ้าไม่ได้บอกก็ต่อท้ายไฟล์
            start = here if found is not None else len(lines) - (not lines[-1])
        end, fresh = start, []
        for row in changes:
            if row[:1] == "+":
                fresh.append(row[1:])
                continue
            if row[:1] == " ":
                fresh.append(lines[end])  # ใช้ของในไฟล์ เพราะที่โมเดลเขียนมาอาจย่อหน้าไม่ตรง
            end += 1
        lines[start:end] = fresh
        here = start + len(fresh)
    return "\n".join(lines)


def _hunks(rows: list[str]) -> list[tuple[str, list[str]]]:
    """แยกตามบรรทัด @@ ซึ่งอาจบอกต่อท้ายว่าเป็นช่วงหลังบรรทัดไหน"""
    hunks: list[tuple[str, list[str]]] = [("", [])]
    for row in rows:
        if row.startswith("@@"):
            hunks.append((re.sub(r"^@@( [-+,\d ]+@@)?", "", row).strip(), []))
        else:
            # บรรทัดว่างหรือบรรทัดเดิมที่ลืมเว้นวรรคนำหน้า
            hunks[-1][1].append(row if row[:1] in tuple(" +-") else f" {row}")
    for _, changes in hunks:
        while changes and changes[-1] == " ":
            changes.pop()
    return hunks


def _find(lines: list[str], old: list[str], start: int) -> int | None:
    """หาจากตำแหน่งเดิมลงไปก่อน ถ้าไม่มีที่ตรงเป๊ะก็ยอมให้ช่องว่างหัวท้ายบรรทัดต่างกันได้"""
    places = [*range(start, len(lines)), *range(start)]
    for tidy in (str, _without_end, _without_ends):
        want = [tidy(line) for line in old]
        for place in places:
            if [tidy(line) for line in lines[place : place + len(old)]] == want:
                return place
    return None


def _lost(path: Path, lines: list[str], old: list[str]) -> str:
    """โมเดลมักจำไฟล์ก่อนที่ตัวเองแก้รอบที่แล้ว บอกไปด้วยว่าตอนนี้บรรทัดนั้นเป็นยังไง"""
    said = f"these lines are not in {path.as_posix()}:\n" + "\n".join(old)
    now = {_without_ends(line): place for place, line in enumerate(lines, 1)}
    for line in map(_without_ends, old):
        if line not in now and (close := difflib.get_close_matches(line, now, 1)):
            place = now[close[0]]
            return f"{said}\n\nLine {place} of the file is now:\n{lines[place - 1]}"
    return said


def _without_end(line: str) -> str:
    return line.lstrip("\ufeff").rstrip()


def _without_ends(line: str) -> str:
    return line.lstrip("\ufeff").strip()


def main() -> None:
    given = sys.argv[1].encode(*ENCODING) if len(sys.argv) > 1 else sys.stdin.buffer.read()
    try:
        files = plan(given.decode(*ENCODING))
    except PatchError as error:
        sys.exit(f"apply_patch changed nothing: {error}")
    for path, text in files.items():
        if text is None:
            path.unlink()
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(text.encode(*ENCODING))
        print("deleted" if text is None else "wrote", path.as_posix())


if __name__ == "__main__":
    main()
