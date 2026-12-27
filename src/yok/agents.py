"""คนแก้กับตัวจับผิด ใช้เหมือนกันทุกงาน ส่วนกติกาว่าอะไรคือผ่านอยู่ที่ Goal ของแต่ละงาน"""

from __future__ import annotations

import re
from abc import ABC, abstractmethod
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

from .lab import Lab
from .loop import DONE, Check, Meter, Model, Outcome, solve
from .sandbox import Sandbox

CRITIC_STEPS = 12
DIFF_LIMIT = 20_000

FIELDS = ("TEST", "SUITE", "WHY", "DISPUTE", "TRY")

ModelFor = Callable[[str], Model]


@dataclass(frozen=True)
class Proof:
    """หลักฐานว่าโค้ดยังผิดอยู่ เช่น เทสต์ที่ล้ม หรือหน้าเว็บที่ตอบไม่เหมือนรุ่นเก่า"""

    command: str  # ทำอะไรถึงเห็น
    output: str  # ผลตอนที่ยังผิด
    note: str  # คำอธิบายให้คนอ่าน
    patch: bytes = b""  # ไฟล์เทสต์ที่เพิ่ม ถ้ามี
    files: tuple[str, ...] = ()


@dataclass(frozen=True)
class Dispute:
    """เรื่องที่คนแก้ยืนยันว่าไม่ต้องแก้ เก็บไว้ให้คนตัดสิน"""

    proof: Proof
    answer: str


@dataclass(frozen=True)
class Repair:
    """ผลงานของคนแก้หนึ่งตัว"""

    actor: str
    model: str
    solved: bool
    reason: str
    steps: int
    patch: bytes
    lines: int
    summary: str
    ignored: tuple[str, ...] = ()
    found: tuple[Proof, ...] = ()  # สิ่งที่ตัวจับผิดเจอแล้วแก้จนผ่าน
    disputes: tuple[Dispute, ...] = ()


@dataclass(frozen=True)
class Bench:
    """ของที่ทุกตัวในงานเดียวกันใช้ร่วมกัน"""

    meter: Meter
    record: Callable[[str, str, dict[str, Any]], None]  # (ใคร, เกิดอะไร, รายละเอียด)
    max_steps: int = 30


@dataclass(frozen=True)
class Finding:
    """ผลตรวจ patch หนึ่งอันในสำเนาสะอาด"""

    ok: bool
    output: str
    failed: tuple[Proof, ...] = ()  # เรื่องที่ยังไม่ผ่าน ถ้าว่างทั้งที่ไม่ ok คือยังไปไม่ถึงขั้นนั้น
    debatable: bool = True  # คนแก้เถียงได้ว่าไม่ต้องแก้ แล้วให้คนตัดสิน


class Goal(ABC):
    """กติกาของงานหนึ่งแบบ: โจทย์คืออะไร ผ่านวัดจากอะไร ตัวจับผิดต้องเอาอะไรมายืนยัน"""

    base: tuple[bytes, ...] = ()  # patch ที่ใส่ให้ก่อนเริ่มแก้ เช่น เทสต์ที่จับบั๊ก
    off_limits: tuple[str, ...] = ()  # ที่ที่ห้ามคนแก้แตะ

    def __init__(self, lab: Lab) -> None:
        self.lab = lab

    @abstractmethod
    def assignment(self, number: int, reviewed: bool) -> tuple[str, str]:
        """คำสั่งกับโจทย์ของคนแก้ตัวที่ number"""

    @abstractmethod
    def check(self, patch: bytes, found: Sequence[Proof], settled: Sequence[Proof]) -> Finding:
        """ตรวจ patch รวมถึงเรื่องที่ตัวจับผิดเคยเจอ (found) เว้นเรื่องที่คนต้องตัดสินแล้ว (settled)"""

    @abstractmethod
    def review(self, tag: str, patch: bytes, known: Sequence[Proof]) -> tuple[str, str]:
        """คำสั่งกับโจทย์ของตัวจับผิด"""

    @abstractmethod
    def read_case(self, text: str, box: Sandbox, tag: str, patch: bytes) -> Proof | Check | None:
        """หลักฐานที่ตัวจับผิดส่งมา หรือเหตุผลที่ยังใช้ไม่ได้ หรือ None ถ้ามันหาที่ผิดไม่เจอ"""

    @abstractmethod
    def object(self, case: Proof, found: Sequence[Proof], box: Sandbox) -> str:
        """บอกคนแก้ว่าตัวจับผิดเจออะไร box คือเครื่องของคนแก้ จะวางอะไรไว้ให้ลองเองก็ได้"""

    def seen(self, box: Sandbox) -> set[str]:
        """เรื่องที่คนแก้เห็นเองแล้วตอนลองในเครื่องของมัน"""
        return set()

    @abstractmethod
    def finish(self, winner: Repair, kept: Sequence[Proof]) -> bytes:
        """patch สุดท้ายที่จะเอาไปใส่ใน repo จริง"""

    @abstractmethod
    def evidence(self, winner: Repair) -> list[str]:
        """อะไรบ้างที่ยืนยันว่าผู้ชนะแก้ถูก เขียนให้คนอ่าน"""


def field(name: str, text: str) -> str:
    """อ่านค่าจากบรรทัดแบบ `TEST: คำสั่ง` ที่โมเดลเขียนไว้ท้ายข้อความ"""
    return next(iter(fields(name, text)), "")


def fields(name: str, text: str) -> list[str]:
    found = re.findall(rf"^[ \t>*-]*{name}:(.+)$", text, re.MULTILINE)
    values = (re.sub(r"^\*+", "", value.strip()).strip() for value in found)
    return [value[1:-1].strip() if value[:1] == value[-1:] == "`" else value for value in values]


def prose(text: str) -> str:
    """ข้อความของโมเดลที่ตัดบรรทัดสำหรับโปรแกรมออกแล้ว"""
    text = re.sub(rf"^[ \t>*-]*(?:{'|'.join(FIELDS)}):.*$", "", text, flags=re.MULTILINE)
    return re.sub(r"\n{3,}", "\n\n", DONE.sub("", text)).strip()


def fix(
    bench: Bench, goal: Goal, number: int, model_for: ModelFor, critic_rounds: int = 0
) -> Repair:
    """ให้ AI หนึ่งตัวแก้จนผ่านกติกาในสำเนาสะอาด และตัวจับผิดหาที่ผิดไม่เจอ"""
    actor = f"fixer-{number}"
    model = model_for(actor)
    found: list[Proof] = []
    disputes: list[Dispute] = []
    shown: set[str] = set()
    rounds = 0

    with goal.lab.box(*goal.base) as box:

        def verify(text: str) -> Check:
            nonlocal rounds
            patch = box.diff(exclude=goal.off_limits)
            ignored = box.changed(goal.off_limits)
            settled = [dispute.proof for dispute in disputes]
            finding = goal.check(patch, found, settled)

            # คนแก้เถียงได้ว่าเรื่องไหนไม่ต้องแก้ แต่ต้องบอกเหตุผล และต้องเป็นเรื่องที่เคยเห็นแล้ว
            answer = field("DISPUTE", text)
            if not text and all(case in found for case in finding.failed):
                answer = "ครบเพดานก่อนจะได้แก้เรื่องนี้"
            known = {case.command for case in finding.failed} <= shown | goal.seen(box)
            settles = finding.failed and finding.debatable and answer and known
            if not finding.ok and not settles:
                shown.update(case.command for case in finding.failed)
                dropped = f"\nEdits to these files were dropped: {', '.join(ignored)}"
                output = finding.output + (dropped if ignored else "")
                return Check(False, output, patch, ignored)
            if finding.failed:
                about = {
                    "notes": [case.note for case in finding.failed],
                    "commands": [case.command for case in finding.failed],
                }
                bench.record(actor, "dispute", {**about, "answer": answer})
                disputes.extend(Dispute(case, answer) for case in finding.failed)
                found[:] = [case for case in found if case not in finding.failed]

            if text and rounds < critic_rounds and not bench.meter.empty:
                rounds += 1
                bench.record(actor, "passed", {"output": finding.output})
                known = [*found, *(dispute.proof for dispute in disputes)]
                case = _challenge(bench, goal, number, rounds, model_for, patch, known)
                if case:
                    found.append(case)
                    shown.add(case.command)
                    return Check(False, goal.object(case, found, box), patch, ignored)
            return Check(True, finding.output, patch, ignored)

        system, task = goal.assignment(number, critic_rounds > 0)
        outcome = work(bench, actor, model, task, system, box, verify, bench.max_steps)
        lines = box.lines(exclude=goal.off_limits)

    repair = Repair(
        actor=actor,
        model=model.name,
        solved=outcome.solved,
        reason=outcome.reason,
        steps=outcome.steps,
        patch=outcome.check.patch,
        lines=lines,
        summary=prose(outcome.closing),
        ignored=outcome.check.ignored,
        found=tuple(found),
        disputes=tuple(disputes),
    )
    bench.record(
        actor,
        "end",
        {
            "solved": repair.solved,
            "reason": repair.reason,
            "steps": repair.steps,
            "lines": repair.lines,
            "patch": repair.patch.decode(errors="replace"),
        },
    )
    return repair


def _challenge(
    bench: Bench,
    goal: Goal,
    number: int,
    round_: int,
    model_for: ModelFor,
    patch: bytes,
    known: Sequence[Proof],
) -> Proof | None:
    """ให้ตัวจับผิดหาเคสที่โค้ดซึ่งแก้แล้วยังพัง คืน None ถ้าหาไม่เจอ"""
    actor = f"critic-{number}"
    tag = f"review_{number}_{round_}"
    case: Proof | None = None

    with goal.lab.box(*goal.base, patch) as box:

        def verify(text: str) -> Check:
            nonlocal case
            answer = goal.read_case(text, box, tag, patch) if text else None
            if isinstance(answer, Check):
                return answer
            case = answer
            return Check(True, case.output if case else "")

        system, task = goal.review(tag, patch, known)
        if known:
            earlier = "\n".join(f"- {proof.note}" for proof in known)
            task += f"\n\nAlready reported, so look for something else:\n{earlier}"
        work(bench, actor, model_for(actor), task, system, box, verify, CRITIC_STEPS)

    if case:
        bench.record(f"fixer-{number}", "caught", show(case))
    else:
        bench.record(f"fixer-{number}", "cleared", {})
    return case


def show(proof: Proof) -> dict[str, Any]:
    return {
        "note": proof.note,
        "command": proof.command,
        "files": list(proof.files),
        "output": proof.output,
        "patch": proof.patch.decode(errors="replace"),
    }


def work(
    bench: Bench,
    actor: str,
    model: Model,
    task: str,
    system: str,
    box: Sandbox,
    verify: Callable[[str], Check],
    max_steps: int,
) -> Outcome:
    bench.record(actor, "begin", {"model": model.name, "system": system, "message": task})
    return solve(
        task,
        model,
        box.run,
        verify,
        system=system,
        meter=bench.meter,
        max_steps=max_steps,
        on_event=lambda kind, data: bench.record(actor, kind, data),
    )
