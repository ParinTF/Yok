"""ที่อื่นใน repo ที่เขียนแบบเดียวกับที่เพิ่งแก้ และของที่ที่อื่นเรียกใช้แต่โค้ดใหม่ไม่ได้เรียก

ที่ผิดแบบเดียวกันมักมีมากกว่าที่เดียว คนที่ทำโค้ดมานานแก้เสร็จแล้วจะค้นหาที่อื่นที่เขียนเหมือนกันก่อนส่งงาน
โมเดลตัวเล็กไม่ค่อยทำ เราจึงค้นให้แล้วถามมันหนึ่งครั้ง การค้นไม่ต้องใช้โมเดล จึงแทบไม่เสียเวลา
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Iterator, Sequence
from dataclasses import dataclass
from pathlib import PurePosixPath

from . import promises
from .promises import is_code

MOST = 5  # ที่คล้ายกันกี่ที่ถึงจะพอ
FILES = 1_000  # repo ใหญ่ดูแค่ไฟล์ที่อยู่ใกล้ที่แก้ก่อน จะได้ค้นเสร็จในไม่กี่วินาที
LONGEST = 160  # ตัวอักษรต่อบรรทัดที่บอก
HELPERS = 3
HOMES = 3
ENOUGH = 0.2  # ต้องคล้ายแค่ไหน ของที่ใช้อยู่แค่สองที่ใน repo ได้ราว 0.3

STRING = r"\"(?:\\.|[^\"\\\n])*\"|'(?:\\.|[^'\\\n])*'|`(?:\\.|[^`\\\n])*`"
INSIDE = re.compile(r"\{([^{}]+)\}")
COMMENT = re.compile(rf"({STRING})|(?://|#|/?\*).*$")
CALL = re.compile(r"\b([A-Za-z_]\w*)\s*(?:<[\w, ]*>)?\(")
INDEX = re.compile(r"\b([A-Za-z_]\w*)\[")
SUM = re.compile(r"([\w.)\]]+)\s*([<>=!]==?|[<>=+*/%-])\s*(?=([\w.(]+))")  # เช่น qty >= BULK
NUMBER = re.compile(r"(?<![\w.])(\d+\.\d+|\d{2,})(?![\w.])")
WORD = re.compile(r"\b[A-Za-z_]\w{3,}\b")
PIECE = re.compile(r"[^\W\d]\w*|\d+|[^\s\w]")
TELLING = frozenset("?=$<>!&|%+-*/[]:^~")  # เครื่องหมายที่บอกได้ว่าบรรทัดนี้ทำอะไร
IMPORT = re.compile(r"^\s*(?:import|from|using|package|namespace|module|export \{|\} from)\b")
DOCS = re.compile(
    r"^[ \t]*[rRuU]?(\"{3}|'{3}).*?\1", re.DOTALL | re.MULTILINE
)  # docstring ของ Python
NOTE = re.compile(r"^\s*(?://|#|/?\*|\"{3}|'{3}|<!--)")
ACCESS = r"(?:(?:public|private|internal|protected|static|async|override|virtual)\s+)+"
DEFINES = re.compile(  # Python กับ Go, JavaScript, C# แล้วก็ฟังก์ชันแบบลูกศร
    r"^\s*(?:async\s+)?(?:def|func(?:\s*\([^)]*\))?)\s+(\w+)\s*\("
    r"|^\s*(?:export\s+)?(?:default\s+)?(?:async\s+)?function\s+(\w+)\s*\("
    rf"|^\s*{ACCESS}[\w<>\[\],.?]+\s+(\w+)\("
    r"|^\s*(?:export\s+)?const\s+(\w+)\s*=\s*(?:async\s*)?\("
)
TYPE = re.compile(
    r"^\s*(?:(?:export|default|public|internal|private|protected|abstract|sealed|static|partial)\s+)*"
    r"(?:class|struct|interface|record|enum|type)\s+(\w+)"
)
# คำที่มีอยู่ทั่วไป เหมือนกันก็ไม่ได้บอกอะไร
COMMON = frozenset(
    """
    if for while switch catch return print printf println len range str int float bool list dict set
    tuple append push pop get items keys values add map filter join format sum min max any all this
    enumerate zip isinstance super init new make error errorf sprintf fatal string number array null
    object select where tolist toarray first firstordefault orderby count tostring equals function
    self none true false undefined void static public private const else elif case default continue
    break class import from using final readonly async await func type struct interface record throw
    nameof typeof raise except finally with lambda yield assert export extends implements decimal
    double long byte
    """.split()
)


@dataclass(frozen=True)
class Place:
    path: str
    line: int
    text: str

    def __str__(self) -> str:
        text = self.text if len(self.text) <= LONGEST else f"{self.text[:LONGEST]}…"
        return f"{self.path}:{self.line} {text}"


def _features(line: str) -> set[str]:
    """สิ่งที่บรรทัดนี้ใช้ ซึ่งถ้าอีกบรรทัดใช้ด้วยแปลว่าอาจทำเรื่องเดียวกัน"""
    code = COMMENT.sub(lambda match: match[1] or "", line)
    found = {f"{name}(" for name in CALL.findall(code) if name.lower() not in COMMON}
    found |= {f"{name}[" for name in INDEX.findall(code) if name.lower() not in COMMON}
    found |= set(NUMBER.findall(code))
    found |= {text for text in re.findall(STRING, code) if len(text) > 4}
    # ในข้อความแบบ $"{total + Fee} บาท" ส่วนที่อยู่ในปีกกาคือโค้ด
    bare = re.sub(STRING, lambda match: f" {' '.join(INSIDE.findall(match[0]))} ", code)
    calls = {name.rstrip("([") for name in found}
    found |= {"".join(parts) for parts in SUM.findall(bare)}
    words = {w for w in WORD.findall(bare) if w.lower() not in COMMON and w not in calls}
    return found | words | set(_shapes(code))


def _shapes(code: str) -> Iterator[str]:
    """รูปร่างของแต่ละช่วงโดยไม่สนชื่อ เช่น `?q=${words}` กับ `?text=${text}` คือ `? w = $` เหมือนกัน"""
    pieces = ["w" if p[0].isalpha() or p[0] == "_" else p for p in PIECE.findall(code)]
    for start in range(len(pieces) - 3):
        shape = pieces[start : start + 4]
        if len(TELLING.intersection(shape)) > 1:
            yield " ".join(shape)


def _weight(feature: str) -> float:
    """คำเดียวกันบอกได้น้อยกว่าการเรียกฟังก์ชันเดียวกัน"""
    return 0.5 if feature.isidentifier() or " " in feature else 1


def _changes(patch: str) -> tuple[dict[str, set[int]], list[str], list[str]]:
    """บรรทัดที่ patch นี้เขียนในไฟล์หลังแก้ บรรทัดเดิมตรงที่แก้ และบรรทัดใหม่

    ถ้าตรงนั้นมีแต่เพิ่ม ไม่ได้ลบอะไร บรรทัดเดิมคือที่อยู่ติดกัน
    """
    touched: dict[str, set[int]] = {}
    old: list[str] = []
    new: list[str] = []
    for part in re.split(r"^(?=diff --git )", patch, flags=re.MULTILINE):
        name = re.search(r"^\+\+\+ b/(.+)$", part, re.MULTILINE)
        for hunk in re.finditer(r"^@@ -\S+ \+(\d+).*\n((?:[ +\-\\].*\n?|\n)*)", part, re.MULTILINE):
            lines = [line for line in hunk[2].splitlines() if not line.startswith("\\")]
            at = int(hunk[1])
            for line in lines:
                if line.startswith("+") and name:
                    touched.setdefault(name[1], set()).add(at)
                    new.append(line[1:])
                at += not line.startswith("-")
            old += [line[1:] for line in lines if line.startswith("-")] or _beside(lines)
    return touched, old, new


def _beside(lines: Sequence[str]) -> list[str]:
    """บรรทัดเดิมที่อยู่ติดกับบรรทัดที่เพิ่ม"""
    added = [place for place, line in enumerate(lines) if line.startswith("+")]
    near = {place + step for place in added for step in (-2, -1, 1, 2)} - set(added)
    return [lines[place][1:] for place in sorted(near) if 0 <= place < len(lines)]


def similar(paths: Iterable[str], read: Callable[[str], str], patch: str) -> list[Place]:
    """บรรทัดที่ยังไม่ได้แก้ แต่ใช้สิ่งเดียวกับบรรทัดที่ถูกแก้ไป read คืนไฟล์หลังแก้แล้ว"""
    touched, old, _ = _changes(patch)
    wanted: set[str] = set().union(*map(_features, old)) if old else set()
    if not wanted:
        return []
    lines = [
        (Place(path, number, line.strip()), _features(line))
        for path in _near(paths, touched)
        for number, line in enumerate(_blank(read(path)).splitlines(), 1)
        if number not in touched.get(path, ())
        if line.strip() and not IMPORT.match(line) and not NOTE.match(line)
    ]
    common = Counter(feature for _, features in lines for feature in features)
    ranked = []
    for place, features in lines:
        shared = features & wanted
        strong = [feature for feature in shared if _weight(feature) == 1]
        score = sum(_weight(feature) / (common[feature] + 1) for feature in shared)
        header = DEFINES.match(place.text) and "=>" not in place.text
        if (strong or len(shared) > 1) and score >= ENOUGH and not header:
            ranked.append((score, place))
    best = sorted(ranked, key=lambda pair: (-pair[0], pair[1].path, pair[1].line))[:MOST]
    return sorted((place for _, place in best), key=lambda place: (place.path, place.line))


def _blank(code: str) -> str:
    """โค้ดเดิมที่ docstring กลายเป็นบรรทัดว่าง ส่วนข้อความหลายบรรทัดอื่นยังอยู่ เพราะ SQL ก็ผิดซ้ำกันได้"""
    return DOCS.sub(lambda match: "\n" * match[0].count("\n"), code)


def _near(paths: Iterable[str], changed: Iterable[str]) -> list[str]:
    """ไฟล์โค้ด เอาไฟล์ที่แก้กับที่อยู่โฟลเดอร์เดียวกันก่อน"""
    files = {*changed}
    folders = {PurePosixPath(path).parent for path in files}

    def far(path: str) -> tuple[bool, bool, str]:
        return path not in files, PurePosixPath(path).parent not in folders, path

    return sorted(filter(is_code, paths), key=far)[:FILES]


def unused(paths: Iterable[str], read: Callable[[str], str], patch: str) -> list[Place]:
    """ฟังก์ชันที่มีคำอธิบายและที่อื่นเรียกใช้อยู่ แต่โค้ดที่เพิ่มเข้ามาไม่ได้เรียก"""
    touched, _, new = _changes(patch)
    code = _near(paths, touched)
    texts = {path: read(path).splitlines() for path in code}
    called = Counter(
        name
        for path, lines in texts.items()
        for number, line in enumerate(lines, 1)
        if number not in touched.get(path, ())
        for name in set(CALL.findall(COMMENT.sub(lambda match: match[1] or "", line)))
        if name != _defined(line)
    )
    mine = set(CALL.findall("\n".join(new)))
    found: dict[str, tuple[int, Place]] = {}
    for path, lines in texts.items():
        said = {promise.line: promise.text for promise in promises.every([path], read)}
        above = 0  # คำอธิบายที่อยู่เหนือฟังก์ชันก่อนหน้าไม่ใช่ของฟังก์ชันนี้
        for number, line in enumerate(lines, 1):
            if not (name := _defined(line)):
                continue
            over = range(number - 1, above, -1)
            places = [number + 1, number + 2, number - 1] if path.endswith(".py") else over
            about = next((place for place in places if place in said), 0)
            above = number
            if about and called[name] and name not in mine and number not in touched.get(path, ()):
                place = Place(path, about, f"{name}: {said[about]}")
                found.setdefault(name, (called[name], place))
    best = sorted(found.values(), key=lambda pair: -pair[0])[:HELPERS]
    return [place for _, place in best]


def homes(paths: Iterable[str], read: Callable[[str], str], patch: str) -> list[str]:
    """ไฟล์ที่ประกาศสิ่งที่ patch นี้เรียกใช้ เทสต์ที่เพิ่งเขียนจึงบอกได้ว่าเรื่องนี้อยู่ตรงไหนของ repo"""
    called = set(CALL.findall("\n".join(_changes(patch)[2])))
    places: dict[str, set[str]] = {}
    for path in filter(is_code, paths):
        for line in read(path).splitlines():
            kind = TYPE.match(line)
            if (name := kind[1] if kind else _defined(line)) in called:
                places.setdefault(name, set()).add(path)
    # ชื่ออย่าง get มีอยู่ทุกที่ จึงบอกได้น้อยกว่าชื่อที่มีที่เดียว
    score: dict[str, float] = defaultdict(float)
    for found in places.values():
        for path in found:
            score[path] += 1 / len(found)
    return sorted(score, key=lambda path: (-score[path], path))[:HOMES]


def _defined(line: str) -> str:
    """ชื่อของฟังก์ชันที่บรรทัดนี้ประกาศ"""
    match = DEFINES.match(line)
    return next(filter(None, match.groups()), "") if match else ""
