"""เรื่องที่รู้อยู่แล้วว่าเป็นต้นเหตุของความต่างหรือ error แบบนี้

AI มักเปิด notes.md อ่านตั้งแต่ต้นแล้วจำโค้ดมาผิด บอกซ้ำตรงตอนที่เจอปัญหาถึงจะได้ใช้
"""

from __future__ import annotations

import re
from pathlib import Path

NOTES = Path(__file__).parents[1] / "notes.md"
LEAD = "Known to cause this, from /opt/yok/notes.md:"
MOST = 3

# ต้นข้อใน notes.md กับสิ่งที่เห็นเมื่อเป็นเพราะข้อนั้น บรรทัดที่ขึ้นต้นด้วย - คือของรุ่นเก่า + คือของรุ่นใหม่
CLUES = {
    "Newtonsoft.Json used to": r"Newtonsoft\.Json",
    "System.Linq.Async clashes": r"AsyncEnumerable",
    '"Could not load type': r"Could not load type",
    'The value of `<input type="date">`': (
        r'^\+.*type="(?:date|month|time|week|number|datetime-local)"|__Invariant'
    ),
    "A DateTime in an address": r"^(?:GET|POST|FORM|PUT) .*\d\d(?::|%3A)\d\d\S*(?:Z\b|%2B)",
    "Newer language data": r"[AP]M\b|上午|下午|(?:Mon|Tues|Wednes|Thurs|Fri|Satur|Sun)day",
    "With InvariantGlobalization": r"CultureNotFound|globalization-invariant",
    "System.Text.Json writes a TimeSpan": r'"totalMilliseconds"',
    "A number in quotes": r'\{.*"\w+": ?"[\d.]+".*\n-400',
    "An API behind a cookie login": r"^\+40[13]$",
    "With `<Nullable>": r"\A(?![\s\S]*^-.*required)[\s\S]*^\+.*required",
    '"certificate chain"': r"certificate chain|pre-login handshake|UntrustedRoot",
    '"cannot have any enabled triggers': r"enabled triggers",
    '"Incorrect syntax near"': r"OPENJSON|Incorrect syntax near",
    '"has pending changes': r"has pending changes",
    "BinaryFormatter throws": r"BinaryFormatter|System\.Drawing",
}


def hints(text: str) -> str:
    """ข้อใน notes.md ที่ตรงกับสิ่งที่เห็น ว่างถ้าไม่มีข้อไหนตรง"""
    items = re.split(r"\n+(?=- |## )", NOTES.read_text("utf-8"))
    found = [
        item.strip()
        for start, clue in CLUES.items()
        if re.search(clue, text, re.MULTILINE)
        for item in items
        if item.startswith(f"- {start}")
    ]
    return "\n".join([LEAD, *found[:MOST]]) if found else ""
