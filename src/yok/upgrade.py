"""งานอัปเกรด .NET: จดว่าเว็บเดิมตอบอะไร แล้วให้ AI ย้ายรุ่นจนทุกคำขอยังได้คำตอบเดิม

เฉลยคือเว็บรุ่นเก่าที่รันอยู่จริง ไม่ใช่เทสต์ที่ใครเขียน จึงใช้ได้แม้ repo ไม่มีเทสต์เลย
"""

from __future__ import annotations

import json
import re
import shlex
import threading
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

from . import dotnet, prompts
from .agents import DIFF_LIMIT, Finding, Goal, ModelFor, Proof, Repair, field, fields
from .dotnet import NEW, label
from .lab import TEST_TIMEOUT, Lab
from .loop import Check
from .pages.browser import parse
from .pages.compare import explain
from .prepare import prepare
from .sandbox import Sandbox, SandboxError, ensure_image, snapshot
from .session import Job, JobError, Listen, Result, Run, compete, open_run, preparing

STEP_TIMEOUT = 300  # build ครั้งแรกต้องโหลด package ด้วย

SETTINGS = "/opt/yok/site.json"
BEFORE = "/opt/yok/before.json"
RESULT = "/tmp/yok/result.json"

Answers = list[dict[str, Any]]  # คำขอกับคำตอบ เรียงตามที่ส่ง


@dataclass(frozen=True, kw_only=True)
class UpgradeJob(Job):
    project: str = ""  # ไฟล์ .csproj ของเว็บ ว่างคือหาเอง
    visits: tuple[str, ...] = ()  # คำขอที่อยากให้ลองเพิ่ม นอกจากที่เดินตามลิงก์เจอ
    env: tuple[tuple[str, str], ...] = ()  # ค่าที่ต้องตั้งตอนเปิดเว็บ
    allowed: tuple[str, ...] = ()  # ที่อยู่ในเน็ตที่ AI ไปได้เพิ่ม นอกจาก NuGet กับที่ repo ใช้อยู่แล้ว
    setup: str | None = None


@dataclass(frozen=True)
class Walk(Proof):
    """คำขอชุดหนึ่งที่รุ่นใหม่ตอบไม่เหมือนรุ่นเก่า"""

    answers: str = "[]"  # คำตอบของรุ่นเก่า เป็น JSON


def run(job: UpgradeJob, model_for: ModelFor, listen: Listen) -> Result:
    with opened(job, listen) as (goal, run_):
        return compete(job, goal, run_, model_for)


@contextmanager
def opened(job: UpgradeJob, listen: Listen) -> Iterator[tuple[UpgradeGoal, Run]]:
    """จดคำตอบของเว็บเดิมให้เสร็จ แล้วเปิดห้องไว้ให้แก้ ออกจากบล็อกแล้วทุกอย่างถูกปิด"""
    try:
        visits = [" ".join(filter(None, parse(request))) for request in job.visits]
    except ValueError as error:
        raise JobError(str(error)) from None
    project, old = dotnet.find_site(job.repo, job.project)
    tests = dotnet.find_tests(job.repo, project)
    files = snapshot(job.repo, skip=job.out.resolve())
    old_files = files.replace(dotnet.without_sdk_pin(job.repo))
    old_image = prepare(
        job.repo,
        old_files,
        ensure_image("dotnet", dotnet.OLD[old]),
        dotnet.restore(project, tests) if job.setup is None else job.setup,
        preparing(listen),
    )
    new_image = ensure_image("dotnet")

    site = {"project": project, "old": old, "date": date.today().isoformat(), "env": dict(job.env)}
    title = f"อัปเกรด {label(old)} เป็น {label(NEW)}"
    with (
        Lab(old_files, old_image, extras=_tools({**site, "framework": old})) as before,
        open_run(job, listen, "upgrade", title) as run_,
        before.box(network=True) as box,
    ):
        run_.record("past", "visiting", {"version": label(old)})
        past = Past(box)
        pages, finished = past.crawl(visits)
        # เทสต์ที่ผ่านบนรุ่นเก่าเท่านั้นที่ใช้ตัดสินรุ่นใหม่ได้ ตอนนี้ไม่มีเน็ตแล้วจึงไม่ลง package ซ้ำ
        kept = [
            f"dotnet test {shlex.quote(test)}"
            for test in tests
            if not box.run(f"dotnet test --no-restore {shlex.quote(test)}", TEST_TIMEOUT).exit_code
        ]
        seen = [
            {"request": page["request"], "status": page["status"], "asset": _is_asset(page)}
            for page in pages
        ]
        run_.record("past", "pages", {"version": label(old), "pages": seen, "tests": kept})

        with Lab(
            files,
            new_image,
            allowed=(*dotnet.NUGET, *dotnet.sources(job.repo), *job.allowed),
            extras=_tools({**site, "framework": NEW}) | {BEFORE: json.dumps([pages]).encode()},
            step_timeout=STEP_TIMEOUT,
        ) as after:
            yield UpgradeGoal(after, past, site, pages, kept, finished), run_


class Past:
    """เว็บรุ่นเก่าที่เปิดไว้ถามได้ตลอดงาน"""

    def __init__(self, box: Sandbox) -> None:
        self._box = box
        self._lock = threading.Lock()  # ตัวจับผิดหลายตัวอาจมาถามพร้อมกัน
        # โค้ดเดิมของเจ้าของ repo ต่อเน็ตตอน build ได้ บางเว็บโหลดไฟล์จาก CDN ตอนนั้น
        # แต่ตอนใช้งานต้องไม่มีเน็ตเหมือนกับรุ่นใหม่ ไม่งั้นจะเทียบกันไม่ได้
        self._pages("--build")
        box.unplug()

    def crawl(self, visits: Sequence[str]) -> tuple[Answers, bool]:
        """เดินดูทั้งเว็บเอง เริ่มจาก visits กับหน้าแรก และบอกว่าดูครบไหม"""
        pages, finished = self._record("--crawl", *visits)
        if all(page["status"] in (0, 404) or page["status"] >= 500 for page in pages):
            error = next(filter(None, (page.get("error") for page in pages)), "")
            asked = "\n".join(f"{page['request']}: {page['status']}" for page in pages[:10])
            raise JobError(
                "เว็บเดิมเปิดขึ้นแต่ไม่มีหน้าไหนใช้ได้ เลยไม่มีอะไรให้เทียบ\n"
                f"{asked}\n{error}\n"
                "ถ้าหน้าแรกไม่ใช่ / ให้บอกด้วย --visit ถ้าเว็บต้องตั้งค่าอะไรก่อนให้ใช้ --env"
            )
        return pages, finished

    def ask(self, requests: Sequence[str]) -> Answers:
        """ส่งคำขอชุดนี้ไปหาเว็บที่เพิ่งเปิดใหม่"""
        return self._record(*requests)[0]

    def _record(self, *options: str) -> tuple[Answers, bool]:
        file = "/tmp/yok/answers.json"
        with self._lock:
            self._pages("--record", file, *options)
            answers = json.loads(self._box.read(file))
        return answers["pages"], answers["finished"]

    def _pages(self, *options: str) -> None:
        done = self._box.run(f"pages {shlex.join(options)}", TEST_TIMEOUT)
        if done.exit_code:
            raise JobError(f"เปิดเว็บเดิมในคอนเทนเนอร์ไม่ได้\n{done.output}")


class UpgradeGoal(Goal):
    def __init__(
        self,
        lab: Lab,
        past: Past,
        site: dict[str, Any],
        pages: Answers,
        tests: Sequence[str],
        finished: bool = True,
    ) -> None:
        super().__init__(lab)
        self._past = past
        self._site = site
        self._pages = pages
        self._tests = tuple(tests)
        self._finished = finished

    def assignment(self, number: int, reviewed: bool) -> tuple[str, str]:
        old = self._site["old"]
        commands = ["pages", *self._tests]
        count = len(self._pages)
        system = prompts.upgrader(number, old, NEW, count, commands, reviewed, self.lab)
        task = (
            f"อัปเกรดเว็บนี้จาก {label(old)} เป็น {label(NEW)}\n\nThe site is {self._site['project']}."
        )
        return system, task

    def check(self, patch: bytes, found: Sequence[Proof], settled: Sequence[Proof]) -> Finding:
        walks = [self._pages, *(json.loads(case.answers) for case in found)]
        # เรื่องที่รอคนตัดสินไม่ต้องตรวจซ้ำ แต่ถ้าหน้านั้นต่างไปจากตอนที่เถียงกัน ถือเป็นเรื่องใหม่
        skip = {(case.command, case.output) for case in settled}
        with self.lab.box(patch, extras={BEFORE: json.dumps(walks).encode()}) as box:
            output, results = self._compare(box)
            if results is None:
                return Finding(False, output)
            crawled = [page for page in results[0] if (page["request"], page["diff"]) not in skip]
            failed = [
                Proof(page["request"], page["diff"], f"{page['request']} ตอบไม่เหมือนเดิม")
                for page in crawled
                if page["diff"]
            ]
            again = zip(found, results[1:], strict=True)
            pairs = [pair for pair in again if (pair[0].command, pair[0].output) not in skip]
            failed += [case for case, pages in pairs if any(page["diff"] for page in pages)]
            if failed:
                checked = [crawled, *(pages for _, pages in pairs)]
                # หน้าที่พังไปเลย จะเถียงว่าไม่เป็นไรไม่ได้
                alive = all(
                    0 < page["status"] < 500 for pages in checked for page in pages if page["diff"]
                )
                return Finding(False, explain(self._site["old"], checked), tuple(failed), alive)
            for command in self._tests:
                done = box.run(command, TEST_TIMEOUT)
                if done.exit_code:
                    lead = "Every request gets the same answer, but this passed on the old version:"
                    return Finding(False, f"{lead}\n$ {command}\n{done.output}")
        return Finding(True, output)

    def _compare(self, box: Sandbox) -> tuple[str, list[Answers] | None]:
        """รัน pages ในสำเนาสะอาด คืนข้อความกับผลของแต่ละคำขอ ผลเป็น None ถ้า build หรือเปิดไม่ได้"""
        done = box.run("pages", TEST_TIMEOUT)
        if done.exit_code not in (0, 1):
            return done.output, None
        try:
            result = json.loads(box.read(RESULT))
        except SandboxError:  # ตัวเทียบเองพัง ไม่ใช่ความผิดของคนแก้
            raise SandboxError(f"เทียบหน้าไม่สำเร็จ\n{done.output}") from None
        return done.output, None if result["error"] else result["walks"]

    def review(self, tag: str, patch: bytes, known: Sequence[Proof]) -> tuple[str, str]:
        system = prompts.upgrade_critic(self._site["old"], NEW, len(self._pages), self.lab)
        diff = patch.decode(errors="replace")[:DIFF_LIMIT]
        asked = "\n".join(page["request"][:200] for page in self._pages[:150])
        task = f"ตรวจการอัปเกรดเว็บนี้\n\nThe upgrade:\n\n{diff}\n\nAlready the same:\n\n{asked}"
        return system, task

    def read_case(self, text: str, box: Sandbox, tag: str, patch: bytes) -> Proof | Check | None:
        requests = fields("TRY", text)
        if not requests:
            return Check(False, "Add one or more lines `TRY: <request>`, or the line `TRY: none`.")
        if requests[0].lower() == "none":
            return None
        try:
            for request in requests:
                parse(request)
            answers = json.dumps(self._past.ask(requests), ensure_ascii=False)
        except (ValueError, JobError) as error:
            return Check(False, str(error))
        with self.lab.box(patch, extras={BEFORE: f"[{answers}]".encode()}) as clean:
            output, results = self._compare(clean)
        if results is None:
            return Check(False, output)
        if not any(page["diff"] for page in results[0]):
            return Check(
                False,
                "Both versions give the same answers to these. Try other requests, or finish with "
                "the line `TRY: none`.",
            )
        note = field("WHY", text) or requests[0]
        return Walk("\n".join(requests), output, note, answers=answers)

    def object(self, case: Proof, found: Sequence[Proof], box: Sandbox) -> str:
        walks = [self._pages, *(json.loads(case.answers) for case in found)]
        box.put({BEFORE: json.dumps(walks).encode()})
        return (
            "Every recorded request still gets the same answer, but a reviewer found one that does "
            f"not: {case.note}\n\n{case.output}\n\n`pages` now sends it too. Make the new version "
            "answer as before. If the difference cannot matter to anyone who uses the site, leave "
            "it and add a line `DISPUTE: <why>` above TASK_DONE."
        )

    def seen(self, box: Sandbox) -> set[str]:
        try:
            result = json.loads(box.read(RESULT))
        except SandboxError:  # ยังไม่เคยสั่ง pages เลย
            return set()
        return {page["request"] for pages in result["walks"] for page in pages if page["diff"]}

    def finish(self, winner: Repair, kept: Sequence[Proof]) -> bytes:
        return winner.patch

    def evidence(self, winner: Repair) -> list[str]:
        old, new = label(self._site["old"]), label(NEW)
        asked = {dispute.proof.command for dispute in winner.disputes}
        same = sum(page["request"] not in asked for page in self._pages)
        rest = f" อีก {len(self._pages) - same} รายการรอคนตัดสิน" if same < len(self._pages) else ""
        lines = [
            f"ส่งคำขอชุดเดียวกัน {len(self._pages)} รายการไปหาเว็บที่รันบน {old} และ {new} "
            f"ได้คำตอบเหมือนกัน {same} รายการ{rest}"
        ]
        lines += [f"`{command}` ผ่านเหมือนก่อนอัปเกรด" for command in self._tests]
        if not self._finished:
            lines.append(
                "**ระวัง** เว็บใหญ่เกินเพดาน เดินดูได้แค่นี้ ถ้ามีหน้าสำคัญที่ไม่อยู่ในรายการให้บอกด้วย --visit"
            )
        with self.lab.box(winner.patch) as box:
            behind = box.run(f"git grep -l '{self._site['old']}' -- '*.csproj' '*.props'").output
        if behind:
            lines.append(f"**ระวัง** ยังมีโปรเจคที่ใช้ {old} อยู่: {', '.join(behind.split())}")
        if loose := [page["request"] for page in self._pages if not _steady(page)]:
            lines.append(
                "**ระวัง** หน้าเหล่านี้เนื้อหาไม่ซ้ำเดิมสักครั้งแม้ในรุ่นเก่า เทียบได้แค่บางส่วน: "
                + ", ".join(f"`{request}`" for request in loose)
            )
        if broken := [page["request"] for page in self._pages if page["status"] >= 500]:
            lines.append(
                "**ระวัง** หน้าเหล่านี้พังตั้งแต่ในรุ่นเก่า ต้องดูเอง: "
                + ", ".join(f"`{request}`" for request in broken)
            )
        return lines


def _steady(page: dict[str, Any]) -> bool:
    return None not in (page["path"], page["head"], page["body"])


def _is_asset(page: dict[str, Any]) -> bool:
    """รูป สไตล์ และสคริปต์ที่หน้าเว็บใช้ ไม่ใช่หน้าที่คนเปิดดู"""
    kinds = r"content-type: (image|font|text/(css|javascript)|application/(font|octet))"
    return any(re.match(kinds, line) for line in page["head"] or ())


def _tools(settings: dict[str, Any]) -> dict[str, bytes]:
    """คำสั่ง pages ที่ทุกคอนเทนเนอร์ของงานนี้ต้องมี วางไว้นอก repo"""
    folder = Path(__file__).parent / "pages"
    tools = {f"/opt/yok/pages/{path.name}": path.read_bytes() for path in folder.glob("*.py")}
    tools["/usr/local/bin/pages"] = b'#!/bin/sh\nPYTHONPATH=/opt/yok exec python3 -m pages "$@"\n'
    tools[SETTINGS] = json.dumps(settings).encode()
    return tools
