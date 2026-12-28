"""ส่งคำขอแทนคนใช้เว็บ: จำ cookie ตามไปหน้าที่ถูกส่งต่อ และกรอกฟอร์มให้"""

from __future__ import annotations

import http.client
import re
import time
from collections.abc import Sequence
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, quote, urlencode, urljoin, urlsplit

from .compare import decode, describe
from .databases import Databases

ANSWER_LIMIT = 30  # วินาทีที่รอคำตอบของหนึ่งคำขอ
FORM_TYPE = "application/x-www-form-urlencoded"
REQUEST = re.compile(r"(GET|HEAD|POST|PUT|PATCH|DELETE|OPTIONS|FORM)\s+(/\S*)\s*(.*)", re.DOTALL)


def parse(request: str) -> tuple[str, str, str]:
    """แยกบรรทัดคำขอเป็น วิธี ที่อยู่ และเนื้อหา เขียนแค่ที่อยู่ก็ได้"""
    request = request.strip()
    if request.startswith("DATA "):  # ไม่ใช่คำขอจริง แต่คือขอดูว่าในตารางมีอะไร
        return "DATA", request[5:].strip(), ""
    found = REQUEST.fullmatch(f"GET {request}" if request.startswith("/") else request)
    if not found:
        raise ValueError(
            f"Cannot read this request: {request}\nWrite it like GET /Orders?page=2, "
            'POST /api/orders {"qty": 2}, FORM /Orders/Create Name=x&Qty=2 or DATA dbo.Orders'
        )
    return found.groups()


class Browser:
    def __init__(self, port: int, log: Path | None = None, data: Databases | None = None) -> None:
        self.page: Page | None = None  # หน้าล่าสุด ถ้าคำตอบเป็น HTML
        self._port = port
        self._log = log
        self._data = data
        self._cookies: dict[str, str] = {}
        self._given: list[str] = []  # Set-Cookie ที่ได้มาตั้งแต่เริ่มคำขอนี้ รวมหน้าที่ผ่านระหว่างทาง

    def visit(self, request: str) -> dict[str, Any]:
        """ส่งคำขอหนึ่งอัน คืนคำตอบในรูปที่เอาไปเทียบได้"""
        verb, path, body = parse(request)
        if verb == "DATA":
            return self._read_table(path)
        if verb != "FORM":
            kinds = {"{": "application/json", "[": "application/json", "<": "text/xml"}
            kind = kinds.get(body[:1], FORM_TYPE)
            return self._go(verb, path, body.encode(), kind) if body else self._go(verb, path)

        # เปิดหน้าที่มีฟอร์มก่อนเหมือนคนใช้จริง เพราะต้องได้รหัสที่ซ่อนอยู่ในฟอร์มมาส่งด้วย
        path, _, number = path.partition("#")
        opened = self._go("GET", path)
        forms = self.page.forms if self.page else []
        place = int(number or 1)
        if place > len(forms):
            opened["path"].append(f"(form {place} is not on this page)")
            return opened
        return self._go(*forms[place - 1].submit(self.page.path, parse_qsl(body, True)))

    def _read_table(self, name: str) -> dict[str, Any]:
        self.page = None
        rows = self._data.rows(name) if self._data else None
        status = 404 if rows is None else 200
        body = ["there is no such table"] if rows is None else rows
        return {"status": status, "path": [str(status)], "head": [], "body": body}

    def _go(
        self, verb: str, path: str, data: bytes | None = None, kind: str = ""
    ) -> dict[str, Any]:
        self.page = None
        self._given = []
        hops: list[str] = []
        start = self._log.stat().st_size if self._log else 0
        while True:
            try:
                status, headers, body = self._ask(verb, path, data, kind)
            except (OSError, http.client.HTTPException) as error:
                failed = [*hops, f"no answer: {error}"]
                return {"status": 0, "path": failed, "head": [], "body": []}
            target = headers.get("location", "") if 300 <= status < 400 else ""
            here = local(path, target) if target else None
            if target:
                hops.append(f"{status} to {here or target}")
            if not here or len(hops) == 10:
                break
            path = here
            if status < 307:  # 307 กับ 308 ให้ส่งซ้ำแบบเดิม นอกนั้นแค่เปิดหน้าใหม่
                verb, data, kind = "GET", None, ""
        kind = headers.get("content-type", "")
        if "html" in kind:
            self.page = Page(path, decode(body, kind) or "")
        answer = describe(hops, status, headers, body, self._given)
        if status >= 500 and self._log:
            answer["error"] = _exception(self._log, start)
        return answer

    def _ask(
        self, verb: str, path: str, data: bytes | None, kind: str
    ) -> tuple[int, dict[str, str], bytes]:
        headers = {"Host": "localhost", "X-Forwarded-Proto": "https", "Accept": "*/*"}
        if self._cookies:
            headers["Cookie"] = "; ".join(map("=".join, self._cookies.items()))
        if kind:
            headers["Content-Type"] = kind
        line = http.client.HTTPConnection("127.0.0.1", self._port, timeout=ANSWER_LIMIT)
        try:
            line.request(verb, quote(path, safe="%/:=&?~+!$,;'@()*[]"), data, headers)
            answer = line.getresponse()
            body = answer.read()
        finally:
            line.close()
        for cookie in answer.headers.get_all("Set-Cookie", []):
            self._given.append(cookie)
            self._remember(cookie)
        names = {name.lower() for name in answer.headers}
        return (
            answer.status,
            {name: ", ".join(answer.headers.get_all(name)) for name in names},
            body,
        )

    def _remember(self, cookie: str) -> None:
        name, _, value = cookie.partition(";")[0].strip().partition("=")
        if value and not re.search(r";\s*(expires=[^;]*1970|max-age=0)", cookie, re.IGNORECASE):
            self._cookies[name] = value
        else:
            self._cookies.pop(name, None)


def local(page: str, link: str) -> str | None:
    """ลิงก์ในหน้า page พาไปที่ไหน คืน None ถ้าออกไปเว็บอื่น"""
    try:
        parts = urlsplit(urljoin(f"https://localhost{page}", link))
    except ValueError:
        return None
    if parts.scheme not in ("http", "https") or parts.hostname != "localhost":
        return None
    return (parts.path or "/") + (f"?{parts.query}" if parts.query else "")


def _exception(log: Path, start: int) -> str:
    """error ที่เว็บพิมพ์ไว้หลังตำแหน่ง start ตัวเขียน log ช้ากว่าคำตอบนิดหนึ่งจึงต้องรอ"""
    for _ in range(10):
        said = log.read_bytes()[start:].decode("utf-8", "replace")
        # บางตัวมีเลขรหัสคั่น เช่น SqlException (0x80131904): ...
        found = re.search(r"\S*(?:Exception|Error)(?: \(0x\w+\))?: ", said)
        if found:
            first, *rest = said[found.start() :].splitlines()[:8]
            # บรรทัดที่ขึ้นด้วยลูกศรคือต้นเหตุที่ซ่อนอยู่ข้างใน
            kept = [line.strip() for line in rest if re.match(r"\s*(--->|at |File name)", line)]
            return "\n".join([first, *kept[:5]])
        time.sleep(0.05)
    return ""


# ---- อ่านหน้าเว็บว่ามีลิงก์ไปไหน และมีฟอร์มอะไรให้กรอก ----

LINKS = {
    "a": "href",
    "area": "href",
    "link": "href",
    "iframe": "src",
    "img": "src",
    "script": "src",
    "source": "src",
}

# ค่าที่ใส่เวลาลองกรอกให้ครบทุกช่อง
SAMPLES = {
    "color": "#336699",
    "date": "2026-01-15",
    "datetime-local": "2026-01-15T10:30",
    "email": "someone@example.com",
    "month": "2026-01",
    "number": "1",
    "password": "Passw0rd!",
    "range": "1",
    "tel": "0812345678",
    "time": "10:30",
    "url": "https://example.com/",
    "week": "2026-W03",
}


class Page(HTMLParser):
    def __init__(self, path: str, text: str) -> None:
        super().__init__(convert_charrefs=True)
        self.path = path
        self.links: list[str] = []
        self.forms: list[Form] = []  # หนึ่งอันต่อหนึ่งปุ่มส่งในฟอร์มแบบ POST
        self.searches: list[Form] = []  # ฟอร์มแบบ GET
        self._form: Form | None = None
        self._open: Field | None = None  # select หรือ textarea ที่ยังอ่านไม่จบ
        self.feed(text)
        self.close()
        self._end_form()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        found = {name: value or "" for name, value in attrs}
        kind = found.get("type", "").lower()
        if LINKS.get(tag) in found:
            self.links.append(found[LINKS[tag]].strip())
        elif tag == "form":
            self._end_form()
            self._form = Form(found)
        elif not self._form or "disabled" in found:
            return
        elif (tag == "button" and kind in ("", "submit")) or kind in ("submit", "image"):
            self._form.buttons.append(found)
        elif tag == "input" and kind not in ("button", "reset", "file"):
            loose = kind in ("checkbox", "radio") and "checked" not in found
            (self._form.loose if loose else self._form.fields).append(Field(kind or "text", found))
        elif tag in ("select", "textarea"):
            self._open = Field(tag, found)
            self._form.fields.append(self._open)
        elif tag == "option" and self._open:
            self._open.options.append(Option(found))

    def handle_data(self, data: str) -> None:
        if not self._open:
            return
        if self._open.kind == "textarea":
            self._open.value += data
        elif self._open.options:
            self._open.options[-1].text += data

    def handle_endtag(self, tag: str) -> None:
        if tag == "form":
            self._end_form()
        elif tag in ("select", "textarea"):
            self._open = None

    def _end_form(self) -> None:
        if not self._form:
            return
        found = self.forms if self._form.method == "post" else self.searches
        # ปุ่มในฟอร์มเดียวกันอาจทำคนละอย่าง เช่น อนุมัติกับไม่อนุมัติ จึงนับเป็นคนละทาง
        found += [self._form.pressed(button) for button in self._form.buttons or [{}]]
        self._form = self._open = None


class Option:
    def __init__(self, attrs: dict[str, str]) -> None:
        self.text = ""
        self.selected = "selected" in attrs
        self._value = attrs.get("value")

    @property
    def value(self) -> str:
        return " ".join(self.text.split()) if self._value is None else self._value


class Field:
    def __init__(self, kind: str, attrs: dict[str, str]) -> None:
        self.kind = kind
        self.name = attrs.get("name", "")
        self.value = attrs.get("value", "on" if kind in ("checkbox", "radio") else "")
        self.options: list[Option] = []
        self._attrs = attrs

    def current(self) -> str:
        """ค่าที่เบราว์เซอร์จะส่งถ้าไม่มีใครแตะช่องนี้"""
        if self.kind == "textarea":
            return self.value.strip("\r\n")
        if self.kind != "select":
            return self.value
        chosen = [option for option in self.options if option.selected] or self.options
        return chosen[0].value if chosen else ""

    def sample(self) -> str:
        """ค่าที่น่าจะผ่านการตรวจของช่องนี้"""
        attrs = self._attrs
        if self.kind == "select":
            return next((option.value for option in self.options if option.value), "")
        if least := attrs.get("min") or attrs.get("data-val-range-min"):
            return least
        if "data-val-number" in attrs:
            return "1"
        shortest = attrs.get("minlength") or attrs.get("data-val-length-min") or "0"
        longest = attrs.get("maxlength") or attrs.get("data-val-length-max") or "999"
        return SAMPLES.get(self.kind, "ทดสอบ").ljust(int(shortest), "ก")[: int(longest)]


class Form:
    def __init__(self, attrs: dict[str, str]) -> None:
        self.action = attrs.get("action", "")
        self.method = attrs.get("method", "get").lower()
        self.kind = attrs.get("enctype", FORM_TYPE).lower()
        self.fields: list[Field] = []
        self.loose: list[Field] = []  # ช่องติ๊กที่ยังไม่ได้ติ๊ก ซึ่งเบราว์เซอร์จะไม่ส่งไป
        self.buttons: list[dict[str, str]] = []

    def pressed(self, button: dict[str, str]) -> Form:
        """ฟอร์มนี้ตอนกดปุ่มหนึ่งปุ่ม"""
        action = button.get("formaction", self.action)
        form = Form({"action": action, "method": self.method, "enctype": self.kind})
        form.fields = [*self.fields, Field("button", button)]
        form.loose = self.loose
        return form

    def values(self, changes: Sequence[tuple[str, str]] = ()) -> list[tuple[str, str]]:
        changed = {name for name, _ in changes}
        kept = [field for field in self.fields if field.name and field.name not in changed]
        return [*((field.name, field.current()) for field in kept), *changes]

    def blanks(self) -> list[tuple[str, str]]:
        """ช่องที่ยังว่าง พร้อมค่าที่น่าจะกรอกได้ ช่องติ๊กติ๊กให้หมด ปุ่มเลือกเอาตัวแรก"""
        empty = [
            field
            for field in self.fields
            if field.name and field.kind not in ("hidden", "button") and not field.current()
        ]
        samples = {field.name: field.sample() for field in empty}
        ticks = [(field.name, field.value) for field in self.loose if field.kind == "checkbox"]
        chosen = {field.name for field in self.fields if field.kind == "radio"}
        radios = {
            field.name: field.value for field in reversed(self.loose) if field.kind == "radio"
        }
        picks = [(name, value) for name, value in radios.items() if name not in chosen]
        filled = [*samples.items(), *ticks, *picks]
        return [(name, value) for name, value in filled if name and value]

    def submit(
        self, page: str, changes: Sequence[tuple[str, str]] = ()
    ) -> tuple[str, str, bytes, str]:
        """คำขอที่เบราว์เซอร์จะส่ง"""
        target = local(page, self.action or page) or page
        values = self.values(changes)
        if self.kind != "multipart/form-data":
            return "POST", target, urlencode(values).encode(), FORM_TYPE
        edge = "yok-form-edge"
        parts = [
            f'--{edge}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'
            for name, value in values
        ]
        body = "".join([*parts, f"--{edge}--\r\n"]).encode()
        return "POST", target, body, f"multipart/form-data; boundary={edge}"
