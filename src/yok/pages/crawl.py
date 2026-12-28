"""เดินดูทั้งเว็บเอง: ตามทุกลิงก์จากหน้าแรก ลองส่งทุกฟอร์มที่เจอ แล้วลองทางเข้าที่เดาไว้จากโค้ด"""

from __future__ import annotations

import re
import time
from collections import deque
from collections.abc import Sequence
from typing import Any
from urllib.parse import parse_qsl, quote

from .browser import Browser, local

MOST_REQUESTS = 300
MOST_SECONDS = 90  # การตรวจหนึ่งครั้งอาจต้องเดินสองรอบ และยังมีเวลา build อีก
SAME_SHAPE = 3  # /Items/1 /Items/2 /Items/3 พอแล้ว ไม่ต้องดูครบทุกชิ้น
LEAVE = re.compile(r"log-?(out|off)|sign-?out", re.IGNORECASE)


def crawl(
    browser: Browser, first: Sequence[str] = (), guesses: Sequence[str] = ()
) -> tuple[list[dict[str, Any]], bool]:
    """คืนทุกคำขอที่ส่งพร้อมคำตอบ เรียงตามลำดับจะได้ส่งซ้ำแบบเดิมได้ และบอกว่าดูครบไหม

    guesses คือคำขอที่อาจไม่มีจริง ลองหลังจากส่งฟอร์มแล้ว API จะได้มีข้อมูลที่เพิ่งบันทึกให้ดูด้วย
    """
    pages: list[dict[str, Any]] = []
    until = time.monotonic() + MOST_SECONDS
    # ดูให้หมดก่อน แล้วค่อยกดส่งอะไร ส่วนการออกจากระบบไว้ท้ายสุด
    looks, sends, leaves = deque([*first, "GET /"]), deque(), deque()
    maybe = deque(guess for guess in guesses if not LEAVE.search(guess))
    asked = set(looks)
    shapes: dict[str, int] = {}

    def is_new(request: str) -> bool:
        """ยังไม่เคยขอ และยังไม่ได้ดูหน้าแบบเดียวกันมาพอแล้ว"""
        shape = _shape(request)
        if request in asked or shapes.get(shape, 0) == SAME_SHAPE:
            return False
        asked.add(request)
        shapes[shape] = shapes.get(shape, 0) + 1
        return True

    def add(queue: deque[str], request: str) -> None:
        if is_new(request):
            (leaves if LEAVE.search(request) else queue).append(request)

    while looks or sends or maybe or leaves:
        if len(pages) == MOST_REQUESTS or time.monotonic() > until:
            return pages, False
        guessed = maybe and not looks and not sends
        request = (looks or sends or maybe or leaves).popleft()
        if guessed and not is_new(request):
            continue
        answer = browser.visit(request)
        if guessed and not 0 < answer["status"] < 400:  # ไม่มีจริง หรือขาดอะไรที่หน้านี้ต้องใช้
            continue
        pages.append({"request": request, **answer})
        page = browser.page
        if not page:
            continue
        for link in page.links:
            if path := local(page.path, link):
                add(looks, f"GET {path}")
        for form in page.searches:
            if path := local(page.path, form.action or page.path):
                for changes in ((), form.blanks()):
                    query = _fields(form.values(changes))
                    add(looks, f"GET {path.partition('?')[0]}" + (f"?{query}" if query else ""))
        for number, form in enumerate(page.forms, 1):
            # ฟอร์มเดียวกันที่โผล่ในหลายหน้า เช่น ช่องสมัครรับข่าวท้ายเว็บ ลองครั้งเดียวพอ
            names = "&".join(sorted({field.name for field in form.fields}))
            shape = _shape(f"FORM {form.action or page.path}?{names}")
            if shape in shapes:
                continue
            shapes[shape] = 1
            place = f"FORM {page.path}" + (f"#{number}" if number > 1 else "")
            queue = leaves if LEAVE.search(form.action) else sends
            queue.append(place)
            if filled := _fields(form.blanks()):
                queue.append(f"{place} {filled}")
    return pages, True


def _shape(request: str) -> str:
    """ที่อยู่ที่ต่างกันแค่ตัวเลขหรือรหัส ถือว่าเป็นหน้าแบบเดียวกัน"""
    path, _, query = request.partition("?")
    names = sorted(name for name, _ in parse_qsl(query, True))
    return re.sub(r"[0-9a-fA-F]{8}-[0-9a-fA-F-]{27}|\d+", "#", path) + "?" + "&".join(names)


def _fields(values: Sequence[tuple[str, str]]) -> str:
    """เขียนค่าในฟอร์มให้คนอ่านออก แปลงเฉพาะตัวที่ทำให้อ่านกลับผิด"""

    def safe(text: str) -> str:
        return re.sub(r"[%&+#=\s]", lambda found: quote(found.group()), text)

    return "&".join(f"{safe(name)}={safe(value)}" for name, value in values)
