"""ทำคำตอบของเว็บให้อยู่ในรูปที่เทียบกันได้ แล้วบอกว่าต่างกันตรงไหน"""

from __future__ import annotations

import difflib
import hashlib
import json
import os
import re
from collections.abc import Sequence
from html import unescape
from typing import Any

NOTES = "/opt/yok/notes.md"  # เรื่องที่รู้กันอยู่แล้วว่า .NET รุ่นใหม่ทำไม่เหมือนเดิม
TOO_BIG = 2_000_000
TEXT = re.compile(r"text/|json|xml|javascript")

# ต่างกันทุกครั้งหรือเป็นเรื่องของตัวเซิร์ฟเวอร์ ไม่ใช่สิ่งที่คนเขียนเว็บกำหนด
SKIP = {"connection", "content-length", "date", "etag", "keep-alive", "last-modified", "location"}
SKIP |= {"server", "set-cookie", "transfer-encoding"}
SKIP_ON_ERROR = SKIP | {"cache-control", "expires", "pragma"}


def describe(
    hops: Sequence[str],
    status: int,
    headers: dict[str, str],
    body: bytes,
    cookies: Sequence[str] = (),
) -> dict[str, Any]:
    """คำตอบหนึ่งอัน path คือถูกส่งต่อไปไหนบ้างจนได้สถานะอะไร นอกนั้นเป็นหัวจดหมายกับเนื้อหา"""
    skip = SKIP_ON_ERROR if status >= 400 else SKIP
    head = [f"{name}: {value}" for name, value in sorted(headers.items()) if name not in skip]
    # .NET เปลี่ยนชื่อชนิดไฟล์ .js เอง เบราว์เซอร์เข้าใจทั้งสองชื่อ
    head = [re.sub(r"\w+/(x-)?javascript", "text/javascript", line) for line in head]
    head += sorted({f"cookie: {_cookie(cookie)}" for cookie in cookies})
    kind = headers.get("content-type", "")
    return {
        "status": status,
        "path": [*hops, str(status)],
        "head": head,
        "body": _lines(body, kind),
    }


def _cookie(text: str) -> str:
    """ชื่อกับเงื่อนไขของ cookie เช่นใช้ได้เฉพาะ https ไม่ดูค่า เพราะถูกเข้ารหัสใหม่ทุกครั้ง"""
    pair, *rules = (part.strip() for part in text.split(";"))
    name, _, value = pair.partition("=")
    # ท้ายชื่อนี้มาจากโฟลเดอร์ที่เว็บอยู่
    name = re.sub(r"^(\.AspNetCore\.Antiforgery)\..*", r"\1", name)
    if not value:
        return f"{name}; removed"
    kept = [re.sub(r"^expires=.*", "expires", rule.lower()) for rule in rules if rule]
    return "; ".join([name, *sorted(kept)])


def decode(body: bytes, kind: str) -> str | None:
    charset = re.search(r"charset=([\w-]+)", kind)
    try:
        return body.decode(charset.group(1) if charset else "utf-8")
    except (LookupError, UnicodeDecodeError):
        return None


def _lines(body: bytes, kind: str) -> list[str]:
    text = decode(body, kind) if TEXT.search(kind) and len(body) < TOO_BIG else None
    if text is None:
        return [f"{len(body)} bytes, sha256 {hashlib.sha256(body).hexdigest()}"] if body else []
    if "json" in kind:
        text = _tidy_json(text)
    elif "html" in kind:
        text = _tidy_html(text)
    lines = (re.sub(r"[ \t]+", " ", line).strip(" \t\r") for line in text.split("\n"))
    return [line for line in lines if line]


# ความต่างใน _tidy_ ทั้งสองอันมาจาก .NET เอง เจอได้ทุกเว็บและไม่มีผลกับคนใช้
# ถ้านับด้วยจะกลบความต่างที่สำคัญ


def _tidy_json(text: str) -> str:
    # เก็บตัวเลขตามที่เขียนมา เพราะ 1200.50 กับ 1200.5 ไม่เหมือนกันสำหรับโปรแกรมที่มาอ่าน
    number = "\ue001{}\ue001".format
    try:
        data = json.loads(text, parse_int=number, parse_float=number, parse_constant=number)
    except ValueError:
        return text
    tidy = json.dumps(data, ensure_ascii=False, indent=1, sort_keys=True)
    tidy = re.sub('"\ue001(.*?)\ue001"', r"\1", tidy)
    # ลิงก์อธิบาย error เปลี่ยนไปชี้มาตรฐาน HTTP ฉบับใหม่
    return re.sub(r'"https://tools\.ietf\.org/html/rfc\d+#section-[\d.]+"', '"(HTTP rfc)"', tidy)


def _tidy_html(text: str) -> str:
    # ช่องซ่อนที่ .NET รุ่นใหม่เพิ่มไว้ใช้เอง
    text = re.sub(r'<input name="__Invariant" type="hidden" value="[^"]*" ?/?>', "", text)
    text = re.sub(r'(?<=class=")[^"]*', lambda found: " ".join(sorted(found[0].split())), text)
    # Razor เขียนภาษาไทยเป็น &#xE01; แปลงกลับให้อ่านออก
    text = re.sub(
        r"&#(x[0-9A-Fa-f]+|\d+);",
        lambda found: letter if (letter := unescape(found[0])) > "\x7f" else found[0],
        text,
    )
    return text.replace("><", ">\n<")


# ---- เทียบ ----

VARIES = "\ue000"  # แทนคำที่รุ่นเก่าเองก็ตอบไม่เหมือนเดิมทุกครั้ง เช่น เวลา หรือรหัสสุ่ม
WORD = re.compile(r"[^\s\"'<>=&;,()]+")
MOST_GROUPS = 8  # แบบของความต่างที่แสดงต่อครั้ง ที่เหลือไว้ดูหลังแก้ชุดแรก
MOST_NAMES = 40
MOST_LINES = 24
WIDTH = 240


def blend(first: dict[str, Any], second: dict[str, Any]) -> dict[str, Any]:
    """รวมคำตอบสองรอบของรุ่นเก่า ส่วนที่ไม่เหมือนกันคือส่วนที่เอาไปเทียบกับรุ่นใหม่ไม่ได้"""
    answer = dict(first)
    for part in ("path", "head", "body"):
        # จำนวนบรรทัดยังไม่เท่ากัน แปลว่าหน้านี้ไม่นิ่งจนเทียบส่วนนั้นไม่ได้เลย
        steady = len(first[part]) == len(second[part])
        answer[part] = [*map(_blend_line, first[part], second[part])] if steady else None
    return answer


def settle(first: dict[str, Any], second: dict[str, Any]) -> dict[str, Any]:
    """คำตอบของรุ่นใหม่ที่ปิดค่าสุ่มไว้แล้ว ความต่างเรื่องเดิมจะได้เขียนเหมือนเดิมทุกครั้งที่ตรวจ"""
    both = blend(first, second)
    return {part: first[part] if value is None else value for part, value in both.items()}


def _blend_line(first: str, second: str) -> str:
    if first == second:
        return first
    if WORD.split(first) != WORD.split(second):
        return VARIES
    pairs = zip(WORD.findall(first), WORD.findall(second))
    words = iter([one if one == two else VARIES for one, two in pairs])
    return WORD.sub(lambda _: next(words), first)


def _fits(old: str, new: str) -> bool:
    if old in (new, VARIES):
        return True
    parts = [re.escape(part) for part in old.split(VARIES)]
    return len(parts) > 1 and bool(re.fullmatch(r"[^\s\"'<>=&;,()]*".join(parts), new))


def difference(old: dict[str, Any], new: dict[str, Any]) -> str:
    """บอกว่ารุ่นใหม่ตอบต่างจากรุ่นเก่าตรงไหน ว่างคือเหมือนกัน"""
    if new.get("error") and old["status"] != new["status"]:
        # หน้าที่พังด้วย error เดียวกันจะได้รวมเป็นเรื่องเดียว ไม่ว่าเดิมแต่ละหน้าตอบอะไร
        return f"+{new['status']}\n{new['error']}"
    rows = _changes(old["path"], new["path"])
    if old["status"] == new["status"]:  # ถ้าคนละสถานะ ที่เหลือย่อมต่างกันอยู่แล้ว
        rows += _changes(old["head"], new["head"]) + _changes(old["body"], new["body"])
    return "\n".join(rows).replace(VARIES, "[varies]")


def _changes(old: list[str] | None, new: list[str]) -> list[str]:
    if old is None:
        return []
    if len(old) == len(new):
        new = [one if _fits(one, two) else two for one, two in zip(old, new)]
    else:
        loose = [line for line in old if VARIES in line]
        new = [next((one for one in loose if _fits(one, line)), line) for line in new]
    # ตัดหัวท้ายที่เหมือนกันออกก่อน ตัวหาความต่างจะได้ไม่ช้ากับหน้าที่ยาวมาก
    start = len(os.path.commonprefix([old, new]))
    end = len(os.path.commonprefix([old[start:][::-1], new[start:][::-1]]))
    old, new = old[start : len(old) - end], new[start : len(new) - end]

    rows: list[str] = []
    for tag, a, b, c, d in difflib.SequenceMatcher(None, old, new).get_opcodes():
        gone, come = old[a:b], new[c:d]
        if tag == "equal":
            continue
        if len(gone) == len(come):  # บรรทัดยาวให้เห็นเฉพาะรอบๆ จุดที่ต่าง
            gone, come = zip(*map(_near, gone, come))
        rows += [f"-{line[:WIDTH]}" for line in gone] + [f"+{line[:WIDTH]}" for line in come]
    if len(rows) > MOST_LINES:
        rows[MOST_LINES:] = [f"... {len(rows) - MOST_LINES} more lines"]
    return rows


def _near(old: str, new: str) -> tuple[str, str]:
    if max(len(old), len(new)) <= WIDTH:
        return old, new
    start = max(0, len(os.path.commonprefix([old, new])) - 80)
    lead = "... " if start else ""
    return lead + old[start:], lead + new[start:]


def explain(old: str, results: Sequence[Sequence[dict[str, Any]]]) -> str:
    """สรุปให้ AI อ่าน ความต่างแบบเดียวกันที่เจอหลายหน้าบอกครั้งเดียว หน้าเว็บของ yok ก็อ่านจากข้อความนี้"""
    pages = [page for pages in results for page in pages]
    groups: dict[str, list[str]] = {}
    for page in pages:
        if page["diff"]:
            groups.setdefault(page["diff"], []).append(page["request"])
    same = len(pages) - sum(map(len, groups.values()))
    hint = f" Look up what changed in {NOTES}." if groups else ""
    parts = [f"{same} of {len(pages)} requests get the same answer as on {old}.{hint}"]
    for diff, requests in [*groups.items()][:MOST_GROUPS]:
        if len(requests) > MOST_NAMES:
            requests[MOST_NAMES:] = [
                f"(and {len(requests) - MOST_NAMES} more with the same change)"
            ]
        parts.append("\n".join([*requests, diff]))
    if len(groups) > MOST_GROUPS:
        parts.append(f"... and {len(groups) - MOST_GROUPS} more kinds of difference")
    return "\n\n".join(parts)
