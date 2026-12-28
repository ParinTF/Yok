"""คำสั่ง pages ในคอนเทนเนอร์

pages                        เทียบทุกคำขอที่จดไว้จากรุ่นเก่า
pages 'GET /Orders' ...      ดูคำตอบของเว็บที่อยู่ใน /work ตอนนี้
pages 'DATA dbo.Orders'      ดูว่าเว็บจดอะไรลงตารางนี้
pages --build                build อย่างเดียว
pages --record FILE ...      จดคำตอบของเว็บที่ build ไว้แล้วลงไฟล์ ใช้กับรุ่นเก่า
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from .browser import Browser, parse
from .compare import blend, difference, explain, settle
from .crawl import crawl
from .hints import hints
from .site import SCRATCH, App, SiteError, build

SETTINGS = Path("/opt/yok/site.json")  # ต้อง build อะไร และเปิดยังไง
BEFORE = Path("/opt/yok/before.json")  # คำตอบของรุ่นเก่า
RESULT = SCRATCH / "result.json"

# รอบสองของรุ่นเก่าเป็นคนละเวลาของวันเดียวกัน ตรงไหนโชว์เวลาจะได้ต่างกันแน่ๆ
# ส่วนวันที่ยังเหมือนกัน จึงยังเทียบได้ว่ารุ่นใหม่เขียนวันที่แบบเดิมไหม
# ใช้เวลาดึกๆ เพราะฐานข้อมูลเดินตามเวลาจริง ของที่มันเพิ่งสร้างจะได้ไม่ดูเหมือนมาจากอนาคต
FIRST, SECOND = "23:10:00", "23:47:36"


def walk(site: dict[str, Any], time: str, requests: Sequence[str]) -> list[dict[str, Any]]:
    """เปิดเว็บขึ้นมาใหม่ แล้วส่งคำขอทีละอันตามลำดับ"""
    with App(site, f"{site['date']} {time}") as app:
        return _visit(Browser(app.port, app.log, app.data), requests)


def _visit(browser: Browser, requests: Sequence[str]) -> list[dict[str, Any]]:
    return [{"request": request, **browser.visit(request)} for request in requests]


def record(
    site: dict[str, Any], requests: Sequence[str], whole: bool, guesses: Sequence[str]
) -> dict[str, Any]:
    """จดคำตอบของรุ่นเก่า เปิดสองรอบเพื่อดูว่าส่วนไหนเปลี่ยนเองอยู่แล้ว"""
    finished = True
    with App(site, f"{site['date']} {FIRST}") as app:
        browser = Browser(app.port, app.log, app.data)
        if whole:
            once, finished = crawl(browser, requests, guesses)
        else:
            once = _visit(browser, requests)
        # หน้าเว็บเหมือนกันไม่พอ ข้อมูลที่เว็บจดลงฐานข้อมูลก็ต้องเหมือนกันด้วย
        tables = [f"DATA {name}" for name in app.data.changed()] if app.data else []
        once += _visit(browser, [table for table in tables if table not in requests])
    again = walk(site, SECOND, [page["request"] for page in once])
    return {"pages": [*map(blend, once, again)], "finished": finished}


def check(
    site: dict[str, Any], walks: Sequence[list[dict[str, Any]]]
) -> list[list[dict[str, Any]]]:
    """ส่งคำขอเดิมทั้งหมดไปหาเว็บใน /work แล้วบอกความต่างของแต่ละคำขอ"""
    results = []
    for pages in walks:
        requests = [page["request"] for page in pages]
        answers = walk(site, FIRST, requests)
        diffs = [*map(difference, pages, answers)]
        if any(diffs):
            answers = [*map(settle, answers, walk(site, SECOND, requests))]
            diffs = [diff and difference(*pair) for diff, *pair in zip(diffs, pages, answers)]
        results.append(
            [
                {"request": request, "status": answer["status"], "diff": diff}
                for request, answer, diff in zip(requests, answers, diffs)
            ]
        )
    return results


def _tell(text: str) -> None:
    """บอกไว้ท้ายสุด เพราะ AI ชอบอ่านแค่ท้ายๆ"""
    print("\n\n".join(filter(None, [text, hints(text)])))


def main() -> int:
    parser = argparse.ArgumentParser(prog="pages")
    parser.add_argument("requests", nargs="*")
    parser.add_argument("--build", action="store_true")
    parser.add_argument("--record", type=Path, metavar="FILE")
    parser.add_argument("--crawl", action="store_true")
    parser.add_argument("--guess", action="append", default=[], metavar="REQUEST")
    args = parser.parse_args()
    site = json.loads(SETTINGS.read_text("utf-8"))
    SCRATCH.mkdir(exist_ok=True)
    result: dict[str, Any] = {"error": "", "walks": []}
    try:
        for request in args.requests:
            parse(request)
        if not args.record:
            build(site)
        if args.record:
            answers = record(site, args.requests, args.crawl, args.guess)
            args.record.write_text(json.dumps(answers, ensure_ascii=False), "utf-8")
        elif args.build:
            pass
        elif args.requests:
            for page in walk(site, FIRST, args.requests):
                print("\n".join([page["request"], *page["path"], *page["head"], "", *page["body"]]))
                print(page.get("error", ""))
        else:
            walks = json.loads(BEFORE.read_text("utf-8"))
            result["walks"] = check(site, walks)
            _tell(explain(site["old"], result["walks"]))
    except (SiteError, ValueError) as error:
        result["error"] = str(error)
        _tell(str(error))
    if not (args.record or args.build or args.requests):
        RESULT.write_text(json.dumps(result, ensure_ascii=False), "utf-8")
    different = any(page["diff"] for pages in result["walks"] for page in pages)
    return 1 if result["error"] or different else 0


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
