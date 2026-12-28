"""เดาจากโค้ดว่าเว็บมีทางเข้าไหนบ้างที่ไม่มีลิงก์ไปถึง เช่น API ที่ JavaScript เรียก

อ่านแบบหยาบๆ ได้ เพราะทุกอันถูกลองกับเว็บเดิมก่อน อันที่เดาผิดเว็บจะตอบว่าไม่มีหน้านี้แล้วถูกตัดทิ้งไป
เอาเฉพาะแบบ GET ส่วนแบบที่ต้องส่งข้อมูลเดาไม่ได้ว่าต้องส่งอะไร
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from pathlib import Path

from .recipes import find

TEXT = r'"(?:[^"\\\n]|\\.)*"'
COMMENT = re.compile(rf"({TEXT})|//[^\n]*|/\*.*?\*/", re.DOTALL)
ATTRIBUTES = rf"((?:\[(?:[^\[\]\"]|{TEXT}|\[[^\]]*\])*\]\s*)*)"
ATTRIBUTE = re.compile(rf"(\w+)\s*(?:\(((?:[^()\"]|{TEXT}|\([^()]*\))*)\))?")
CONTROLLER = re.compile(
    rf"{ATTRIBUTES}public\s+(?:(?:sealed|partial)\s+)*class\s+(\w+)Controller\b"
)
ACTION = re.compile(
    rf"{ATTRIBUTES}public\s+(?:(?:async|virtual|override|new)\s+)*[\w<>\[\],.?\s]+?\s(\w+)\s*"
    r"\(((?:[^()]|\([^()]*\))*)\)\s*(?:=>|\{)"
)
HANDLER = re.compile(r"\bOnGet(?!Async\b)(\w+?)(?:Async)?\s*\(((?:[^()]|\([^()]*\))*)\)")
MAPPED = re.compile(rf"\bMap(?:Get|HealthChecks)\(\s*({TEXT})")
PAGE = re.compile(rf"^\s*@page\b[ \t]*({TEXT})?", re.MULTILINE)
SLOT = re.compile(r"\{([^{}]+)\}")

OTHER_VERBS = {"HttpPost", "HttpPut", "HttpPatch", "HttpDelete", "HttpHead", "HttpOptions"}
NUMBERS = {"int", "long", "short", "byte", "uint", "decimal", "double", "float"}
NOT_ASKED = re.compile(r"\[From(?:Services|Header|Body|Route)|\bCancellationToken\b|=")


def guess(repo: Path) -> list[str]:
    """คำขอแบบ GET ที่น่าจะมีจริง ไม่ซ้ำกัน"""
    paths: list[str] = []
    for file in sorted(find(repo, "*.cshtml")):
        paths += _page(file)
    for file in sorted(find(repo, "*.cs")):
        code = COMMENT.sub(lambda found: found[1] or " ", _read(file))
        paths += _controllers(code)
        paths += [path for text in MAPPED.findall(code) if (path := _fill(text[1:-1])) is not None]
    return [f"GET {path}" for path in dict.fromkeys(paths)]


def _page(file: Path) -> Iterator[str]:
    """Razor Page หนึ่งหน้า กับ handler ที่ JavaScript เรียกผ่าน ?handler="""
    text = _read(file)
    found = PAGE.search(text)
    folders = [*file.parent.parts]
    if not found or "Pages" not in folders or file.stem == "Error" or file.stem[:1] == "_":
        return
    top = len(folders) - 1 - folders[::-1].index("Pages")
    area = [folders[top - 1]] if folders[top - 2 : top - 1] == ["Areas"] else []
    name = [] if file.stem == "Index" else [file.stem]
    path = _fill("/".join([*area, *folders[top + 1 :], *name]), (found[1] or '""')[1:-1])
    if path is None:
        return
    yield path
    behind = file.with_name(f"{file.name}.cs")
    code = COMMENT.sub(
        lambda hit: hit[1] or " ", text + (_read(behind) if behind.is_file() else "")
    )
    for handler, parameters in HANDLER.findall(code):
        yield f"{path}?" + "&".join([f"handler={handler}", *_query(parameters, set())])


def _controllers(code: str) -> Iterator[str]:
    starts = [*CONTROLLER.finditer(code)]
    for place, found in enumerate(starts):
        end = starts[place + 1].start() if place + 1 < len(starts) else len(code)
        outside, controller = _attributes(found[1]), found[2]
        # ที่อยู่ที่เขียนเป็นค่าคงที่ เช่น [Route(Paths.Api)] อ่านจากไฟล์นี้ไฟล์เดียวไม่รู้
        if None in outside.values():
            continue
        for attributes, name, parameters in ACTION.findall(code[found.end() : end]):
            inside = _attributes(attributes)
            if None in inside.values() or inside.keys() & (OTHER_VERBS | {"NonAction"}):
                continue
            words = {
                "area": outside.get("Area", ""),
                "controller": controller,
                "action": inside.get("ActionName") or name.removesuffix("Async"),
            }
            own = inside.get("HttpGet") or inside.get("Route") or ""
            if "Route" in outside or own:
                given = [own] if own.startswith(("/", "~/")) else [outside.get("Route", ""), own]
            else:
                given = ["{area?}" if not words["area"] else "[area]", "[controller]", "[action]"]
            template = "/".join(given)
            for word, value in words.items():
                template = re.sub(rf"\[{word}\]", value, template, flags=re.IGNORECASE)
            path = _fill(template)
            if path is not None:
                query = _query(parameters, {slot.split(":")[0] for slot in SLOT.findall(template)})
                yield path + (f"?{'&'.join(query)}" if query else "")


def _attributes(text: str) -> dict[str, str | None]:
    """ชื่อกับข้อความแรกในวงเล็บ ค่าเป็น None ถ้าในวงเล็บไม่ใช่ข้อความที่เขียนไว้ตรงๆ"""
    found: dict[str, str | None] = {}
    for name, inside in ATTRIBUTE.findall(text):
        name = name.removesuffix("Attribute")
        if name not in {"Route", "HttpGet", "Area", "ActionName", "NonAction", *OTHER_VERBS}:
            continue
        first = re.match(rf"\s*(?:template:\s*)?({TEXT})", inside)
        plain = not inside.strip() or re.match(r"\s*(?:Name|Order)\s*=", inside)
        found.setdefault(name, first[1][1:-1] if first else "" if plain else None)
    return found


def _query(parameters: str, taken: set[str]) -> list[str]:
    """ตัวเลขที่ต้องมีใส่เป็น 1 นอกนั้นปล่อยว่าง"""
    wanted = []
    for parameter in re.split(r",(?![^<\[]*[>\]])", parameters):
        kind, _, name = re.sub(r"\[[^\]]*\]\s*", "", parameter).strip().rpartition(" ")
        if kind in NUMBERS and name not in taken and not NOT_ASKED.search(parameter):
            wanted.append(f"{name}=1")
    return wanted


def _fill(*templates: str) -> str | None:
    """ใส่ค่าลงในช่องของที่อยู่ คืน None ถ้าเดาไม่ได้ว่าต้องใส่อะไร"""
    whole = "/".join(templates)
    if templates[-1].startswith(("/", "~/")):
        whole = templates[-1]
    parts = []
    for part in whole.lstrip("~").split("/"):
        slots = SLOT.findall(part)
        if any(slot[0] == "*" or ":guid" in slot or ":regex" in slot for slot in slots):
            return None
        if len(slots) == 1 and part == f"{{{slots[0]}}}" and re.search(r"\?$|=", slots[0]):
            continue  # ช่องที่ไม่ใส่ก็ได้
        parts.append(SLOT.sub(lambda slot: "a" if ":alpha" in slot[1] else "1", part))
    return "/" + "/".join(filter(None, parts))


def _read(path: Path) -> str:
    return path.read_text("utf-8-sig", "replace")
