"""หลายทีมทำงานเดียวกันโดยไม่เห็นกัน แล้วเอาเทสต์ของทุกทีมมาสอบทุกคำตอบ

ทีมหนึ่งคือคนเขียนเทสต์ คนแก้ และตัวจับผิด ทีมที่มองข้ามเรื่องหนึ่งจะมองข้ามทั้งในเทสต์และในโค้ด จึงผ่าน
เทสต์ของตัวเองเสมอ แต่ทีมที่คิดแยกกันมักไม่มองข้ามเรื่องเดียวกัน เทสต์ของทีมหนึ่งจึงจับที่ผิดของอีกทีมได้
และคำตอบที่ผ่านของทุกทีมก็เชื่อได้มากกว่าคำที่ AI บอกว่าเสร็จ
"""

from __future__ import annotations

import re
import shutil
from collections.abc import Callable, Iterable, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from contextlib import AbstractContextManager
from dataclasses import dataclass, field, replace
from functools import reduce
from operator import add
from pathlib import Path
from typing import Any

from . import bugs
from .agents import TOO_LATE, Dispute, ModelFor, Proof, Repair, prose, show, touched
from .bugs import TEST_FILE, BugJob
from .lab import Lab
from .loop import Usage
from .models import ModelError
from .promises import is_code
from .report import CAREFUL
from .sandbox import SandboxError
from .session import Cross, JobError, Listen, Result, Run, conclude
from .web import events

AT_ONCE = 4  # สอบพร้อมกันกี่คอนเทนเนอร์
NOBODY = "ไม่มีใครผ่าน แม้แต่ทีมที่เขียนมันเอง"


@dataclass(frozen=True)
class Attempt:
    """คำตอบของทีมหนึ่ง อ่านจากสมุดจดของทีมนั้น"""

    number: int
    model: str
    fix: bytes  # ว่างถ้าไม่มีคำตอบเลย แต่เทสต์ของทีมยังใช้สอบทีมอื่นได้
    tests: tuple[Proof, ...]
    finished: bool = True  # ผ่านเทสต์และตัวจับผิดของทีมเองแล้ว ไม่ได้หมดเวลาก่อน
    refused: Mapping[str, str] = field(default_factory=dict)  # คำสั่งของเทสต์ที่คนแก้บอกว่าผิด
    suite: str = ""
    edits: bytes = b""  # ที่ทีมนี้แก้ในเทสต์เดิม เพราะมันคุมแบบเดิมที่ขอให้เปลี่ยน
    objection: str = ""  # เหตุผลที่คนแก้บอกว่าเทสต์ผิด ซึ่งยังตกลงกันไม่ได้จนหมดเวลา
    summary: str = ""
    steps: int = 0
    seconds: float = 0
    usage: Usage = Usage()

    @property
    def lines(self) -> int:
        lines = self.fix.decode(errors="replace").splitlines()
        return sum(line[:1] in ("+", "-") and line[:3] not in ("+++", "---") for line in lines)

    @property
    def places(self) -> frozenset[str]:
        """ไฟล์โค้ดเดิมที่คำตอบนี้แก้ ไม่นับไฟล์ใหม่ เทสต์ และเอกสาร"""
        files = re.findall(r"^--- a/(.+)$", self.fix.decode(errors="replace"), re.MULTILINE)
        return frozenset(file for file in files if is_code(file) and not TEST_FILE.search(file))


@dataclass(frozen=True)
class Row:
    """เทสต์หนึ่งอันกับผลของทุกคำตอบ None คือสอบไม่ได้"""

    team: int  # 0 คือเทสต์เดิมของ repo ซึ่ง test.patch คือที่บางทีมแก้ให้ตรงกับที่ขอ
    test: Proof
    passed: tuple[bool | None, ...]


def run(job: BugJob, count: int, at_once: int, model_for: ModelFor, listen: Listen) -> Result:
    """ให้ทุกทีมทำในเครื่องนี้ พร้อมกันไม่เกิน at_once ทีม แล้วสอบไขว้"""

    def play(number: int, folder: Path) -> None:
        def hear(event: dict[str, Any]) -> None:
            if told := _as_team(number, event):
                run_.record(told.pop("actor"), told.pop("event"), told)

        team = replace(job, number=number, folder=folder)
        try:
            bugs.run(team, model_for, bugs.unasked, hear)
        except (JobError, ModelError, SandboxError) as error:  # ทีมอื่นทำต่อได้
            failed.append(error)

    failed: list[Exception] = []
    numbers = range(1, count + 1)
    with _opened(job, numbers, listen) as (run_, lab):
        if job.new:
            _, names = bugs.settle(run_.bench, lab, job.bug, model_for("planner"))
            job = replace(job, bug=bugs.agree(job.bug, names))
        folders = {number: _place(run_, number) for number in numbers}
        with ThreadPoolExecutor(at_once) as pool:
            list(pool.map(play, folders.keys(), folders.values()))
        if len(failed) == count:
            raise failed[0]
        return _settle(job, run_, lab, folders)


def judge(job: BugJob, folders: dict[int, Path], listen: Listen) -> Result:
    """สอบไขว้งานที่แต่ละทีมทำมาจากคนละเครื่อง"""
    with _opened(job, folders, listen) as (run_, lab):
        told = [_as_team(number, e) for number, folder in folders.items() for e in events(folder)]
        run_.record.replay([event for event in told if event])
        for number, folder in folders.items():
            shutil.copytree(folder, _place(run_, number))
        return _settle(job, run_, lab, {number: _place(run_, number) for number in folders})


def _as_team(number: int, event: dict[str, Any]) -> dict[str, Any] | None:
    """เหตุการณ์ของทีมหนึ่งในแบบที่จดรวมกับทีมอื่นได้ ส่วนที่เป็นของทั้งงานไม่ต้องจดซ้ำ"""
    actor = event["actor"]
    if actor == "job":
        if event["event"] != "error":
            return None
        actor = "fixer"
    role = actor.partition("-")[0]
    return {**event, "actor": f"{role}-{number}", "team": number}


def _opened(
    job: BugJob, teams: Iterable[int], listen: Listen
) -> AbstractContextManager[tuple[Run, Lab]]:
    if not job.bug:
        raise JobError("บอกอาการของบั๊กด้วย เพราะแต่ละทีมต้องเขียนเทสต์ของตัวเอง")
    return bugs.opened(job, listen, teams=tuple(teams))


def _place(run_: Run, number: int) -> Path:
    return run_.folder / "teams" / str(number)


def read(folder: Path, number: int) -> Attempt | None:
    """คำตอบของทีมหนึ่ง ถ้าหมดเวลาก่อนก็ใช้เท่าที่มี ไม่มีอะไรใช้ได้เลยคืน None"""
    try:
        trace = events(folder)
    except FileNotFoundError:
        return None
    seen: dict[str, list[dict[str, Any]]] = {}
    said: dict[str, str] = {}  # คำล่าสุดของแต่ละตัว
    closing = ""
    for event in trace:
        seen.setdefault(event["event"], []).append(event)
        if event["event"] == "reply":
            said[event["actor"]] = event["text"]
        elif event["event"] == "claim":
            closing = said.get(event["actor"], "")

    answers = zip(seen.get("proof", []), seen.get("answer", []), strict=False)
    accepted = [proof for proof, answer in answers if not answer["wish"]]
    tests = tuple(_proof(event) for event in [*accepted[-1:], *seen.get("caught", [])])
    finish = seen.get("finish", [{}])[-1]
    fix = next((e["patch"] for e in seen.get("end", []) if e["actor"] == finish.get("winner")), "")
    finished = bool(fix)
    refused = {
        command: event["answer"]
        for event in seen.get("dispute", [])
        for command in event["commands"]
        if event["answer"] != TOO_LATE
    }
    objection = seen["appeal"][-1]["answer"] if "appeal" in seen and not finished else ""
    if tests and objection:  # ทำให้เทสต์ของทีมเองผ่านไม่ได้ และเคยบอกว่ามันผิด
        refused.setdefault(tests[0].command, objection)
    if objection and seen.get("appealed", [{}])[-1].get("changed"):
        objection = ""  # เรื่องนั้นแก้ให้แล้ว ไม่ใช่สิ่งที่ยังติดอยู่
    if not fix and "claim" in seen:
        # หมดเวลาก่อน หรือไม่ผ่านเทสต์ของทีมเอง ซึ่งเทสต์นั้นก็ผิดได้ จึงให้เทสต์ของทุกทีมช่วยกันตัดสิน
        fix = seen["claim"][-1]["patch"]
    if not tests and not fix:
        return None
    replies = seen.get("reply", [])
    return Attempt(
        number=number,
        model=seen["begin"][0]["model"],
        fix=fix.encode(),
        tests=tests,
        finished=finished,
        refused=refused,
        suite=next((event["command"] for event in seen.get("suite", []) if event["ok"]), ""),
        edits=accepted[-1].get("edits", "").encode() if accepted else b"",
        objection=objection,
        summary=finish.get("summary") or prose(closing),
        steps=len(replies),
        seconds=trace[-1]["t"],
        usage=reduce(add, (Usage(**event["usage"]) for event in replies), Usage()),
    )


def _proof(event: dict[str, Any]) -> Proof:
    patch = event["patch"].encode()
    return Proof(event["command"], event["output"], event["note"], patch, tuple(event["files"]))


def _tests(attempts: Sequence[Attempt]) -> list[tuple[int, Proof]]:
    """เทสต์ทุกอันที่จะใช้สอบ บอกด้วยว่าของทีมไหน"""
    suites: dict[tuple[str, bytes], Proof] = {}
    for attempt in attempts:
        # ต่อให้ทีมนี้แก้เทสต์เดิม ก็ยังต้องสอบกับของที่ไม่ได้แก้ด้วย ทีมอื่นอาจไม่เห็นว่าต้องแก้
        for edits in dict.fromkeys([b"", attempt.edits]) if attempt.suite else ():
            whose = f" ที่ทีม {attempt.number} แก้ให้ตรงกับที่ขอ" if edits else ""
            note = f"เทสต์เดิมของ repo `{attempt.suite}`{whose}"
            # แต่ละทีมหาคำสั่งรันเทสต์เดิมเอง ที่ต่างกันแค่ python กับ python3 คืออันเดียวกัน
            key = re.sub(r"^python3\b", "python", attempt.suite), edits
            suites.setdefault(key, Proof(attempt.suite, "", note, edits, tuple(touched(edits))))
    return [
        *((0, suite) for suite in suites.values()),
        *((attempt.number, test) for attempt in attempts for test in attempt.tests),
    ]


def cross(
    lab: Lab,
    tests: Sequence[tuple[int, Proof]],
    fixes: Sequence[bytes],
    tell: Callable[[int, Row], None] = lambda place, row: None,
) -> list[Row]:
    """รันเทสต์ทุกอันกับคำตอบทุกอัน ในสำเนาสะอาดคนละใบ"""

    def passes(test: Proof, fix: bytes) -> bool | None:
        try:
            return lab.check([test.command], test.patch, fix).ok
        except SandboxError:  # เช่น คำตอบนี้สร้างไฟล์ชื่อเดียวกับเทสต์
            return None

    rows = []
    with ThreadPoolExecutor(AT_ONCE) as pool:
        waiting = [[pool.submit(passes, test, fix) for fix in fixes] for _, test in tests]
        for place, ((team, test), cells) in enumerate(zip(tests, waiting, strict=True)):
            rows.append(Row(team, test, tuple(cell.result() for cell in cells)))
            tell(place, rows[-1])
    return rows


def _counted(rows: Sequence[Row]) -> list[Row]:
    """แถวที่ใช้ตัดสินว่าใครถูก เทสต์เดิมนับด้วยเมื่อแต่ละทีมเห็นไม่ตรงกันว่ามันต้องแก้ไหม"""
    contested = any(row.test.patch for row in rows if not row.team)
    return [row for row in rows if row.team or contested]


def _corrections(rows: Sequence[Row], place: int, own: bytes) -> bytes | None:
    """ที่ต้องแก้ในเทสต์เดิมเพื่อให้คำตอบนี้ผ่าน ไม่ต้องแก้ดีที่สุด รองลงมาคือแบบของทีมเอง

    None คือไม่ผ่านไม่ว่าแบบไหน แปลว่าทำของเดิมพัง
    """
    ways: dict[bytes, bool] = {}
    for row in rows:
        if not row.team:
            ways[row.test.patch] = ways.get(row.test.patch, True) and row.passed[place] is True
    passed = [edits for edits, good in ways.items() if good] if ways else [b""]
    return min(passed, key=lambda edits: (edits != b"", edits != own), default=None)


def _choose(
    able: Sequence[Attempt], rows: Sequence[Row]
) -> tuple[int, list[int], tuple[str, ...]] | None:
    """เลือกหนึ่งคำตอบ พร้อมทุกคำตอบที่เป็นพวกเดียวกัน และไฟล์ที่พวกนั้นแก้แต่คำตอบนี้ไม่ได้แก้

    คำตอบที่ผ่านเทสต์ชุดเดียวกันเป๊ะคือพวกเดียวกัน เลือกพวกที่จำนวนคนคูณจำนวนเทสต์ที่ผ่านมากสุด ทีมที่เข้าใจ
    ผิดอยู่ทีมเดียวผ่านเทสต์ของตัวเองเสมอ ถ้านับแค่เทสต์ที่ผ่านมันจะชนะ วิธีนี้มาจาก CodeT (Chen และคณะ 2022)
    """
    groups: dict[tuple[bool, ...], list[int]] = {}
    for place, one in enumerate(able):
        works = any(row.passed[place] for row in rows if row.team)
        if works and _corrections(rows, place, one.edits) is not None:
            passed = tuple(row.passed[place] is True for row in _counted(rows))
            groups.setdefault(passed, []).append(place)
    if not groups:
        return None
    alike = groups[max(groups, key=lambda passed: (len(groups[passed]) * sum(passed), sum(passed)))]

    def order(place: int) -> tuple[int, bool, int]:
        """เทสต์แยกกันไม่ออกแล้ว เอาอันที่แก้ไฟล์เดิมครบที่สุดก่อน แล้วอันที่ทีมของมันเองตรวจจนจบ

        เพราะเรื่องที่มีทีมเดียวเห็น มักเป็นที่ผิดแบบเดียวกันในอีกไฟล์
        """
        one = able[place]
        return -len(one.places), not one.finished, one.lines

    best = min(alike, key=order)
    seen = frozenset[str]().union(*(able[place].places for place in alike))
    return best, alike, tuple(sorted(seen - able[best].places))


def _settle(job: BugJob, run_: Run, lab: Lab, folders: dict[int, Path]) -> Result:
    """สอบไขว้แล้วเลือกคำตอบ"""
    attempts = [team for number, folder in folders.items() if (team := read(folder, number))]
    able = [attempt for attempt in attempts if attempt.fix]
    tests = _tests(attempts)
    run_.record(
        "job",
        "teams",
        {
            "able": [attempt.number for attempt in able],
            "tests": [{"team": team, **show(test)} for team, test in tests],
        },
    )
    numbered = dict(
        enumerate(
            cross(
                lab,
                tests,
                [attempt.fix for attempt in able],
                lambda place, row: run_.record(
                    "job", "row", {"test": place, "passed": [*row.passed]}
                ),
            )
        )
    )
    # ถ้าแม้แต่ทีมที่เขียนก็ทำให้ผ่านไม่ได้ แทบทุกครั้งคือเทสต์ที่คิดเลขผิด ไม่ควรถ่วงทุกคน แต่คนต้องได้เห็น
    refused = {attempt.number: attempt.refused for attempt in attempts}
    void = {
        place: Dispute(row.test, refused[row.team].get(row.test.command, ""))
        for place, row in numbered.items()
        if row.team and True not in row.passed
    }
    ignored = {
        place: f"{NOBODY} คนแก้ในทีมนี้บอกว่า{dispute.answer}" if dispute.answer else NOBODY
        for place, dispute in void.items()
    }
    if any(row.test.patch for row in numbered.values() if not row.team):
        # ทุกทีมเห็นตรงกันว่าเทสต์เดิมล้าสมัย ของที่ยังไม่ได้แก้จึงไม่ต้องถ่วงใคร
        ignored |= {
            place: "ทุกคำตอบเปลี่ยนสิ่งที่มันคุมอยู่ตามที่ขอ"
            for place, row in numbered.items()
            if not row.team and not row.test.patch and True not in row.passed
        }
    rows = [row for place, row in numbered.items() if place not in ignored]
    if chosen := _choose(able, rows):
        best, alike, beyond = chosen
        ours = {*touched(_corrections(rows, best, able[best].edits) or b"")}
        ignored |= {
            place: "คำตอบที่เลือกแก้เทสต์ไฟล์เดียวกันนี้ไปอีกแบบ และผ่านแบบนั้นแล้ว"
            for place, row in numbered.items()
            if not row.team and row.test.patch and row.passed[best] is False
            if {*row.test.files} <= ours
        }
        rows = [row for place, row in numbered.items() if place not in ignored]
    if ignored:
        run_.record("job", "void", {"tests": ignored})
    repairs = [_repair(attempt) for attempt in attempts]
    missed = {
        _actor(attempt): [row.test.note for row in rows if row.passed[place] is False]
        for place, attempt in enumerate(able)
    }
    winner, kept, patch, evidence, exam = None, [], b"", [], None
    if chosen:
        doubts = [f"ทีมอื่นแก้ `{file}` ด้วย แต่คำตอบนี้ไม่ได้แตะ" for file in beyond]
        if not any(able[place].finished for place in alike):
            doubts.append("ยังไม่มีทีมไหนที่ได้คำตอบแบบนี้ตรวจจนจบ")
        theirs = _counted(rows)
        exam = Cross(
            teams=len({row.team for row in theirs if row.team}),
            tests=len(theirs),
            passed=sum(row.passed[best] is True for row in theirs),
            against=tuple(row.test for row in rows if row.passed[best] is False),
            void=tuple(void.values()),
            doubts=tuple(doubts),
        )
        winner = next(repair for repair in repairs if repair.actor == _actor(able[best]))
        kept, patch, evidence = _finish(lab, able[best], rows, best)
    result = Result(
        folder=run_.folder,
        title=run_.title,
        winner=winner,
        repairs=tuple(repairs),
        kept=tuple(kept),
        missed={actor: notes for actor, notes in missed.items() if notes},
        evidence=tuple(evidence),
        patch=patch,
        seconds=run_.record.seconds,
        usage=reduce(add, (attempt.usage for attempt in attempts), Usage()),
        cross=exam,
    )
    conclude(job, run_, result)
    return result


def _actor(attempt: Attempt) -> str:
    return f"team-{attempt.number}"


def _repair(attempt: Attempt) -> Repair:
    return Repair(
        actor=_actor(attempt),
        model=attempt.model,
        solved=bool(attempt.fix),
        reason="done" if attempt.fix else "max_steps",
        steps=attempt.steps,
        patch=attempt.fix,
        lines=attempt.lines,
        summary=attempt.summary,
        objection=attempt.objection,
    )


def _finish(
    lab: Lab, winner: Attempt, rows: Sequence[Row], best: int
) -> tuple[list[Proof], bytes, list[str]]:
    """คำตอบที่เลือกพร้อมเทสต์ที่ควรเก็บไว้ใน repo คือของทีมเอง กับของทีมอื่นที่จับที่ผิดซึ่งของทีมเองจับไม่ได้"""
    suite = [winner.suite] if winner.suite else []
    edits = _corrections(rows, best, winner.edits) or b""

    def whole(tests: Sequence[Proof]) -> bytes | None:
        """รวมเป็น patch เดียว None ถ้าเทสต์อยู่ด้วยกันไม่ได้ เช่น ตั้งชื่อฟังก์ชันซ้ำกัน"""
        try:
            patch = lab.combine(winner.fix, edits, *(test.patch for test in tests))
        except SandboxError:
            return None
        return patch if lab.check([*(test.command for test in tests), *suite], patch).ok else None

    kept: list[Proof] = []
    patch = whole(kept)
    if patch is None:
        raise SandboxError("คำตอบที่เลือกตรวจซ้ำแล้วไม่ผ่าน")
    good = [row for row in rows if row.team and row.passed[best] is True]
    caught: set[int] = set()
    for row in sorted(good, key=lambda row: row.team != winner.number):
        new = {place for place, ok in enumerate(row.passed) if ok is False} - caught
        if (new or row.team == winner.number) and (more := whole([*kept, row.test])):
            kept, patch, caught = [*kept, row.test], more, caught | new

    files = ", ".join(f"`{name}`" for test in kept for name in test.files)
    evidence = [f"เพิ่มเทสต์ {files}"] if files else []
    evidence += [f"`{command}` ผ่านในสำเนาสะอาดของ repo" for command in suite]
    evidence += bugs.corrected(edits)
    if not suite:
        evidence.append(f"{CAREFUL} ไม่มีเทสต์เดิมที่ใช้ได้ เลยยืนยันไม่ได้ว่าส่วนอื่นไม่พังไปด้วย")
    return kept, patch, evidence
