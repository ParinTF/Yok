"""คำสั่ง pages ในคอนเทนเนอร์

pages                        เทียบทุกคำขอที่จดไว้จากรุ่นเก่า
pages 'GET /Orders' ...      ดูคำตอบของเว็บที่อยู่ใน /work ตอนนี้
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
from .site import SCRATCH, App, SiteError, build

SETTINGS = Path("/opt/yok/site.json")  # ต้อง build อะไร และเปิดยังไง
BEFORE = Path("/opt/yok/before.json")  # คำตอบของรุ่นเก่า
RESULT = SCRATCH / "result.json"

# รอบสองของรุ่นเก่าเป็นคนละเวลาของวันเดียวกัน ตรงไหนโชว์เวลาจะได้ต่างกันแน่ๆ
# ส่วนวันที่ยังเหมือนกัน จึงยังเทียบได้ว่ารุ่นใหม่เขียนวันที่แบบเดิมไหม
MORNING, LATER = "09:00:00", "10:11:12"


def walk(site: dict[str, Any], time: str, requests: Sequence[str]) -> list[dict[str, Any]]:
    """เปิดเว็บขึ้นมาใหม่ แล้วส่งคำขอทีละอันตามลำดับ"""
    with App(site, f"{site['date']} {time}") as app:
        browser = Browser(app.port, app.log)
        return [{"request": request, **browser.visit(request)} for request in requests]


def record(site: dict[str, Any], requests: Sequence[str], whole: bool) -> dict[str, Any]:
    """จดคำตอบของรุ่นเก่า เปิดสองรอบเพื่อดูว่าส่วนไหนเปลี่ยนเองอยู่แล้ว"""
    finished = True
    if whole:
        with App(site, f"{site['date']} {MORNING}") as app:
            once, finished = crawl(Browser(app.port, app.log), requests)
    else:
        once = walk(site, MORNING, requests)
    again = walk(site, LATER, [page["request"] for page in once])
    return {"pages": [*map(blend, once, again)], "finished": finished}


def check(
    site: dict[str, Any], walks: Sequence[list[dict[str, Any]]]
) -> list[list[dict[str, Any]]]:
    """ส่งคำขอเดิมทั้งหมดไปหาเว็บใน /work แล้วบอกความต่างของแต่ละคำขอ"""
    results = []
    for pages in walks:
        requests = [page["request"] for page in pages]
        answers = walk(site, MORNING, requests)
        diffs = [*map(difference, pages, answers)]
        if any(diffs):
            answers = [*map(settle, answers, walk(site, LATER, requests))]
            diffs = [diff and difference(*pair) for diff, *pair in zip(diffs, pages, answers)]
        results.append(
            [
                {"request": request, "status": answer["status"], "diff": diff}
                for request, answer, diff in zip(requests, answers, diffs)
            ]
        )
    return results


def main() -> int:
    parser = argparse.ArgumentParser(prog="pages")
    parser.add_argument("requests", nargs="*")
    parser.add_argument("--build", action="store_true")
    parser.add_argument("--record", type=Path, metavar="FILE")
    parser.add_argument("--crawl", action="store_true")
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
            answers = record(site, args.requests, args.crawl)
            args.record.write_text(json.dumps(answers, ensure_ascii=False), "utf-8")
        elif args.build:
            pass
        elif args.requests:
            for page in walk(site, MORNING, args.requests):
                print("\n".join([page["request"], *page["path"], *page["head"], "", *page["body"]]))
                print(page.get("error", ""))
        else:
            walks = json.loads(BEFORE.read_text("utf-8"))
            result["walks"] = check(site, walks)
            print(explain(site["old"], result["walks"]))
    except (SiteError, ValueError) as error:
        result["error"] = str(error)
        print(error)
    if not (args.record or args.build or args.requests):
        RESULT.write_text(json.dumps(result, ensure_ascii=False), "utf-8")
    different = any(page["diff"] for pages in result["walks"] for page in pages)
    return 1 if result["error"] or different else 0


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
