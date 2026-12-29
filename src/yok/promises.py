"""ประโยคในคอมเมนต์ที่บอกว่าอะไรควรเกิดขึ้น

ตัวจับผิดที่อ่านโค้ดเองมักอ่านเจอแล้วข้ามไป ยิ่งเรื่องที่อยู่คนละไฟล์กับที่แก้ยิ่งข้ามง่าย จึงดึงออกมาเป็นข้อๆ
แล้วให้แต่ละทีมเริ่มจากคนละข้อ เรื่องที่ทีมหนึ่งมองข้ามอีกทีมจะได้เห็น
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Iterator, Sequence
from dataclasses import dataclass
from pathlib import PurePosixPath

MOST = 12  # กี่ข้อถึงจะพอ ยิ่งยาวโมเดลที่รันบน CPU ยิ่งอ่านนาน
LONGEST = 400  # ตัวอักษรต่อข้อ
SHORTEST = 12  # ตัวอักษร สั้นกว่านี้มักเป็นแค่ชื่อของสิ่งที่อยู่ข้างล่าง
TEAMS = 5  # ทีมไหนเริ่มข้อไหน แบ่งวนทุกห้าข้อ

# ข้อความในเครื่องหมายคำพูดต้องอ่านไปด้วย ไม่งั้น // ใน "https://..." จะดูเหมือนคอมเมนต์
STRINGS = r""""(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'"""
SLASHES = re.compile(
    rf"//+(?P<line>[^\n]*)|/\*(?P<block>.*?)\*/|{STRINGS}|`(?:\\.|[^`\\])*`", re.DOTALL
)
HASHES = re.compile(
    r"^[ \t]*[rRuU]?(?P<quote>\"{3}|'{3})(?P<block>.*?)(?P=quote)|\#(?P<line>[^\n]*)"
    rf"|(?P<other>\"{{3}}|'{{3}}).*?(?P=other)|{STRINGS}",
    re.DOTALL | re.MULTILINE,
)
LANGUAGES = {
    ".py": HASHES,
    **dict.fromkeys(
        (
            *(".cs", ".cshtml", ".go", ".java", ".js", ".jsx", ".kt", ".mjs", ".php", ".razor"),
            *(".rs", ".svelte", ".swift", ".ts", ".tsx", ".vue"),
        ),
        SLASHES,
    ),
}

# คอมเมนต์ที่เขียนให้โปรแกรมอ่าน หรือไม่ได้พูดถึงสิ่งที่โค้ดทำ
NOT_FOR_PEOPLE = re.compile(
    r"^[\W_]*(?:!|@ts-|c8 |copyright|coverage|end ?region|eslint|fixme|go:|istanbul|licen[sc]e"
    r"|nolint|noqa|prettier|pragma|pylint|region|resharper|ruff|spdx|todo|type:|\+build)",
    re.IGNORECASE,
)

GENERATED = re.compile(r"auto-?generated|@generated|do not edit", re.IGNORECASE)


@dataclass(frozen=True)
class Promise:
    path: str
    line: int
    text: str

    def __str__(self) -> str:
        return f"{self.path}:{self.line} {self.text}"


def is_code(path: str) -> bool:
    return PurePosixPath(path).suffix.lower() in LANGUAGES


def find(
    paths: Iterable[str], read: Callable[[str], str], changed: Sequence[str] = ()
) -> list[Promise]:
    """ทุกข้อใน repo เล็กๆ ถ้าเยอะเกินไปเอาของไฟล์ที่แก้ก่อน แล้วค่อยไฟล์ที่อยู่โฟลเดอร์เดียวกัน

    ถ้าเยอะเกินไปและยังไม่รู้ว่าจะแก้ไฟล์ไหน คืนว่าง เพราะบอกไม่ได้ว่าข้อไหนเกี่ยว
    """
    folders = {PurePosixPath(path).parent for path in changed}

    def far(path: str) -> tuple[int, str]:
        near = PurePosixPath(path).parent in folders
        return 0 if path in changed else 1 if near else 2, path

    found: list[Promise] = []
    for path in sorted(paths, key=far):
        found += every([path], read)
        if len(found) > MOST:
            return found[:MOST] if changed else []
    return sorted(found, key=lambda promise: (promise.path, promise.line))


def every(paths: Iterable[str], read: Callable[[str], str]) -> Iterator[Promise]:
    """ทุกข้อในไฟล์พวกนี้ ไม่จำกัดจำนวน"""
    for path in paths:
        if pattern := LANGUAGES.get(PurePosixPath(path).suffix.lower()):
            text = read(path)
            if not GENERATED.search(text[:1000]):
                yield from _comments(path, text, pattern)


def listed(promises: Sequence[Promise]) -> str:
    return "\n".join(f"{number}. {promise}" for number, promise in enumerate(promises, 1))


def share(promises: Sequence[Promise], turn: int) -> str:
    """เลขของข้อที่ตัวจับผิดตัวนี้ควรเริ่ม ทีมแรกๆ ได้ข้อยาวๆ ซึ่งมักสัญญาไว้หลายเรื่อง"""
    longest = sorted(range(1, len(promises) + 1), key=lambda n: -len(promises[n - 1].text))
    mine = longest[turn - 1 :: TEAMS] or [longest[(turn - 1) % len(longest)]]
    return " and ".join(map(str, mine))


def _comments(path: str, text: str, pattern: re.Pattern[str]) -> Iterator[Promise]:
    first = last = 0  # คอมเมนต์ที่กำลังต่อกันอยู่
    said = ""
    for match in pattern.finditer(text):
        block, line = match["block"], match["line"]
        if block is None and line is None:
            continue
        begins = text.count("\n", 0, match.start()) + 1
        alone = not text[text.rfind("\n", 0, match.start()) + 1 : match.start()].strip()
        if said and line is not None and alone and begins == last + 1:
            said += f"\n{line}"
        else:
            yield from _tidy(path, first, said)
            first, said = begins, line if block is None else block
        last = begins if block is None and alone else -1
    yield from _tidy(path, first, said)


def _tidy(path: str, line: int, text: str) -> Iterator[Promise]:
    lines = (re.sub(r"^[\s*/!]+|<[^<>\n]+>", " ", part) for part in text.splitlines())
    words = " ".join(" ".join(lines).split())
    if sum(map(str.isalpha, words)) >= SHORTEST and not NOT_FOR_PEOPLE.match(words):
        yield Promise(path, line, words if len(words) <= LONGEST else f"{words[:LONGEST]}…")
