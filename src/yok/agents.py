"""คนแก้กับตัวจับผิด ใช้เหมือนกันทุกงาน ส่วนกติกาว่าอะไรคือผ่านอยู่ที่ Goal ของแต่ละงาน"""

from __future__ import annotations

import re
import shlex
from abc import ABC, abstractmethod
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from typing import Any

from .lab import Lab
from .loop import (
    DONE,
    HOW,
    LEAD,
    NOTHING,
    Check,
    CommandResult,
    Meter,
    Model,
    Outcome,
    Share,
    solve,
)
from .sandbox import Sandbox

CRITIC_STEPS = 12
MOST_FILES = 150  # รายชื่อไฟล์ที่บอกให้ตั้งแต่ต้น จะได้ไม่ต้องเสียรอบแรกไปกับ ls
WHOLE = 6_000  # repo ที่มีโค้ดไม่เกินกี่ไบต์ถึงจะแปะให้อ่านทั้งหมดตั้งแต่แรก
DIFF_LIMIT = 20_000

FIELDS = ("TEST", "SUITE", "WHY", "DISPUTE", "TRY", "NAME")

# ถ้าไม่บอก พอแก้ตามตัวจับผิดแล้ว ข้อความปิดงานจะเล่าแค่เรื่องที่เพิ่งแก้
WHOLE_STORY = (
    "People see only your last reply, so describe the whole change in it, not just this part."
)

TOO_LATE = "ครบเพดานก่อนจะได้แก้เรื่องนี้"

ModelFor = Callable[[str], Model]

# บรรทัดที่โปรแกรมอ่าน ไม่มี WHY เพราะอันนั้นเขียนให้คน
FOR_US = re.compile(rf"{LEAD}(?:TEST|SUITE|DISPUTE|TRY|NAME)[*`]*:.*$", re.MULTILINE)

UNREADABLE = "The person who asked reads Thai and"  # หน้าเว็บดูจากคำนี้ว่าไม่ใช่เพราะงานผิด
THAI = re.compile(r"[\u0e00-\u0e7f]")
STRANGE = re.compile(
    r"[\u0400-\u04ff\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af]+"
)  # รัสเซีย ญี่ปุ่น จีน เกาหลี


@dataclass(frozen=True)
class Proof:
    """หลักฐานว่าโค้ดยังผิดอยู่ เช่น เทสต์ที่ล้ม หรือหน้าเว็บที่ตอบไม่เหมือนรุ่นเก่า"""

    command: str  # ทำอะไรถึงเห็น
    output: str  # ผลตอนที่ยังผิด
    note: str  # คำอธิบายให้คนอ่าน
    patch: bytes = b""  # ไฟล์เทสต์ที่เพิ่ม ถ้ามี
    files: tuple[str, ...] = ()
    edits: bytes = b""  # ที่แก้ในเทสต์เดิม เพราะมันคุมแบบเดิมที่ขอให้เปลี่ยน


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
    reviewed: bool = True  # False คือตัวจับผิดตัวล่าสุดหยุดไปก่อนจะสรุปได้
    objection: str = ""  # เหตุผลที่คนแก้บอกว่าเกณฑ์ตรวจผิด ซึ่งยังตกลงกันไม่ได้


@dataclass(frozen=True)
class Bench:
    """ของที่ทุกตัวในงานเดียวกันใช้ร่วมกัน"""

    meter: Meter
    record: Callable[[str, str, dict[str, Any]], None]  # (ใคร, เกิดอะไร, รายละเอียด)
    max_steps: int = 30
    review_tokens: int = 0  # ตัวจับผิดเขียนได้กี่ token ต่อรอบ 0 คือไม่จำกัด

    def short(self) -> Bench:
        """โต๊ะของตัวที่เขียนได้จำกัด"""
        if not self.review_tokens:
            return self
        return replace(self, meter=Share(self.meter, self.review_tokens))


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
    handed: tuple[str, ...] = ()  # ไฟล์ที่เราเอาไปวางเพิ่มในเครื่องของคนแก้เองระหว่างทาง
    about: tuple[str, ...] = ()  # ไฟล์ที่ต้องได้อ่านแน่ๆ

    def __init__(self, lab: Lab) -> None:
        self.lab = lab

    def guards(self, name: str) -> bool:
        """ห้ามคนแก้แตะไฟล์นี้ไหม"""
        return any(f"{name}/".startswith(f"{path.rstrip('/')}/") for path in self.off_limits)

    @abstractmethod
    def assignment(self, number: int, reviewed: bool) -> tuple[str, str]:
        """คำสั่งกับโจทย์ของคนแก้ตัวที่ number"""

    @abstractmethod
    def check(self, patch: bytes, found: Sequence[Proof], settled: Sequence[Proof]) -> Finding:
        """ตรวจ patch รวมถึงเรื่องที่ตัวจับผิดเคยเจอ (found) เว้นเรื่องที่คนต้องตัดสินแล้ว (settled)"""

    @abstractmethod
    def review(self, turn: int, tag: str, patch: bytes, known: Sequence[Proof]) -> tuple[str, str]:
        """คำสั่งกับโจทย์ของตัวจับผิด turn ที่ต่างกันเริ่มดูจากคนละเรื่อง"""

    def beside(self, script: str, tag: str, patch: bytes) -> str:
        """สิ่งที่บอกตัวจับผิดเพิ่มท้ายผลของคำสั่งที่มันเพิ่งรัน ว่างคือไม่มีอะไรจะบอก"""
        return ""

    @abstractmethod
    def read_case(self, text: str, box: Sandbox, tag: str, patch: bytes) -> Proof | Check | None:
        """หลักฐานที่ตัวจับผิดส่งมา หรือเหตุผลที่ยังใช้ไม่ได้ หรือ None ถ้ามันหาที่ผิดไม่เจอ"""

    @abstractmethod
    def object(self, case: Proof, found: Sequence[Proof], box: Sandbox) -> str:
        """บอกคนแก้ว่าตัวจับผิดเจออะไร box คือเครื่องของคนแก้ จะวางอะไรไว้ให้ลองเองก็ได้"""

    def look_back(self, patch: bytes, box: Sandbox) -> tuple[str, list[str]]:
        """สิ่งที่ควรดูอีกครั้งก่อนส่งงาน กับรายการที่บอกคนได้ ว่างคือไม่มีอะไรต้องดู"""
        return "", []

    def appeal(self, actor: str, reason: str, patch: bytes, box: Sandbox) -> str:
        """คนแก้บอกว่าเกณฑ์ตรวจผิดเอง คืนคำตอบที่จะบอกมัน ว่างคือไม่มีใครดูให้ใหม่ได้"""
        return ""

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


def fields(name: str, text: str, whole: bool = False) -> list[str]:
    """ทุกบรรทัดแบบนั้น whole คือเอาคำอธิบายที่อยู่นอกเครื่องหมาย ` มาด้วย"""
    # โมเดลตัวเล็กชอบเขียน `คำสั่ง && TASK_DONE` ถ้าไม่ตัดออก คำสั่งนี้จะล้มทุกครั้งแม้เทสต์ผ่าน
    text = re.sub(r"[ \t]*(?:&&|;)[ \t]*TASK_DONE\b", "", text)
    text = re.sub(rf"[ \t]({name}: none)[ \t]*$", r"\n\1", text, flags=re.MULTILINE)  # ต่อท้ายประโยค
    values = []
    for lead, tail, value in re.findall(rf"{LEAD}{name}([*`]*):(.+)$", text, re.MULTILINE):
        value = value.strip().lstrip("*").strip()
        if whole:
            value = value.replace("`", "")
        elif lead.count("`") > tail.count("`"):  # ครอบทั้งบรรทัด เช่น `TEST: pytest -q`
            value = value.partition("`")[0].strip()
        elif value[:1] == value[-1:] == "`":
            value = value[1:-1].strip()
        values.append(value)
    return values


def carried(text: str, before: str) -> str:
    """ขอให้ส่งข้อความปิดงานใหม่ บางตัวเขียนมาแค่ส่วนที่คนอ่าน บรรทัดสำหรับโปรแกรมจึงเอาจากอันก่อน"""
    if not text or FOR_US.search(text):
        return text
    return "\n".join([text, *(match[0] for match in FOR_US.finditer(before))])


def prose(text: str) -> str:
    """ข้อความของโมเดลที่ตัดบรรทัดสำหรับโปรแกรมออกแล้ว"""
    text = re.sub(rf"{LEAD}(?:{'|'.join(FIELDS)})[*`]*:.*$", "", text, flags=re.MULTILINE)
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
    looked = False
    reviewed = True
    objection = ""

    def given() -> list[str]:
        """เทสต์ที่เราวางไว้ให้คนแก้ลองรัน ไม่ใช่สิ่งที่คนแก้ทำ"""
        cases = [*found, *(dispute.proof for dispute in disputes)]
        return [*goal.handed, *(name for case in cases for name in case.files)]

    def leave(cases: Sequence[Proof], answer: str) -> None:
        """ไม่แก้เรื่องพวกนี้ ให้คนตัดสิน"""
        about = {"notes": [case.note for case in cases]}
        about["commands"] = [case.command for case in cases]
        bench.record(actor, "dispute", {**about, "answer": answer})
        disputes.extend(Dispute(case, answer) for case in cases)

    with goal.lab.box(*goal.base) as box:

        def dropped() -> list[str]:
            """ไฟล์ที่คนแก้แตะแล้วไม่นับ"""
            return [name for name in box.changed() if goal.guards(name)]

        def verify(text: str) -> Check:
            nonlocal rounds, looked, reviewed, objection
            guarded = dropped()
            patch = box.diff(exclude=[*guarded, *given()])
            ignored = tuple(name for name in guarded if name not in given())
            if text:  # เก็บไว้ดูว่าตอนที่มันบอกว่าเสร็จ งานหน้าตาเป็นยังไง
                bench.record(actor, "claim", {"patch": patch.decode(errors="replace")})
            settled = [dispute.proof for dispute in disputes]
            finding = goal.check(patch, found, settled)
            answer = field("DISPUTE", text)

            # ยังไม่ผ่านตั้งแต่เกณฑ์หลัก แต่คนแก้บอกว่าเกณฑ์นั้นเองที่ผิด ให้คนเขียนเกณฑ์ดูใหม่
            if text:
                objection = "" if finding.ok or finding.failed else answer
            if text and objection and (told := goal.appeal(actor, answer, patch, box)):
                finding = goal.check(patch, found, settled)
                if finding.ok:
                    objection = ""
                else:
                    finding = replace(finding, output=f"{told}\n\n{finding.output}")

            # คนแก้เถียงได้ว่าเรื่องไหนไม่ต้องแก้ แต่ต้องบอกเหตุผล และต้องเป็นเรื่องที่เคยเห็นแล้ว
            if not text and all(case in found for case in finding.failed):
                answer = TOO_LATE
            known = {case.command for case in finding.failed} <= shown | goal.seen(box)
            settles = finding.failed and finding.debatable and answer and known
            if not finding.ok and not settles:
                shown.update(case.command for case in finding.failed)
                told = f"\nEdits to these files were dropped: {', '.join(ignored)}"
                output = finding.output + (told if ignored else "")
                return Check(False, output, patch, ignored)
            if finding.failed:
                leave(finding.failed, answer)
                found[:] = [case for case in found if case not in finding.failed]

            if text and not looked:
                looked = True
                told, places = goal.look_back(patch, box)
                if told:
                    bench.record(actor, "look_back", {"places": places})
                    return Check(False, f"{told}\n\n{WHOLE_STORY}", patch, ignored)

            if rounds < critic_rounds and not bench.meter.empty:
                rounds += 1
                bench.record(actor, "passed", {"output": finding.output})
                known = [*found, *(dispute.proof for dispute in disputes)]
                case, reviewed = _challenge(bench, goal, number, rounds, model_for, patch, known)
                if case and text:
                    found.append(case)
                    shown.add(case.command)
                    told = f"{goal.object(case, found, box)}\n\n{WHOLE_STORY}"
                    return Check(False, told, patch, ignored)
                if case:  # คนแก้หมดรอบแล้ว อย่างน้อยคนอ่านต้องได้รู้
                    leave([case], TOO_LATE)
            return Check(True, finding.output, patch, ignored)

        system, task = goal.assignment(number, critic_rounds > 0)
        outcome = work(bench, actor, model, task, system, box, verify, bench.max_steps, goal.about)
        lines = box.lines(exclude=[*dropped(), *given()])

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
        reviewed=reviewed,
        objection=objection,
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
) -> tuple[Proof | None, bool]:
    """ให้ตัวจับผิดหาเคสที่โค้ดซึ่งแก้แล้วยังพัง และบอกว่ามันดูจนจบไหม หรือหยุดไปก่อนจะสรุปได้"""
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

        def run(script: str) -> CommandResult:
            done = box.run(script)
            more = goal.beside(script, tag, patch)
            return replace(done, output=f"{done.output}\n\n{more}") if more else done

        system, task = goal.review(number + round_ - 1, tag, patch, known)
        if known:
            earlier = "\n".join(f"- {proof.note}" for proof in known)
            task += f"\n\nAlready reported, so look for something else:\n{earlier}"
        about = [*touched(patch), *goal.about]
        model = model_for(actor)
        outcome = work(
            bench.short(), actor, model, task, system, box, verify, CRITIC_STEPS, about, run
        )

    finished = outcome.reason == "done"
    if case:
        bench.record(f"fixer-{number}", "caught", show(case))
    else:
        bench.record(f"fixer-{number}", "cleared", {"finished": finished})
    return case, finished


def touched(patch: bytes) -> list[str]:
    """ไฟล์ที่ patch นี้แก้หรือเพิ่ม"""
    return re.findall(r"^\+\+\+ b/(.+)$", patch.decode(errors="replace"), re.MULTILINE)


def show(proof: Proof) -> dict[str, Any]:
    shown = {
        "note": proof.note,
        "command": proof.command,
        "files": list(proof.files),
        "output": proof.output,
        "patch": proof.patch.decode(errors="replace"),
    }
    return shown | ({"edits": proof.edits.decode(errors="replace")} if proof.edits else {})


def _look(box: Sandbox, about: Sequence[str]) -> str:
    """สิ่งที่ต้องเปิดดูอยู่แล้ว ให้มาตั้งแต่แรก แต่ละรอบที่ไม่ต้องเสียไปคือเวลาที่คนไม่ต้องรอ"""
    git = "git -c core.quotepath=off"
    listed = box.run(f"{git} ls-files | head -{MOST_FILES}").output
    names, lead = list(about), "What is in the ones that matter most, so do not open them again:"
    if int(box.run("git grep -Ih '' | wc -c").output) <= WHOLE:
        names = box.run(f"{git} grep -Il ''").output.splitlines()
        lead = "What is in them, so do not open them again:"
    show = """[ -f "$name" ] && printf '=== %s ===\\n' "$name" && cat -- "$name" && echo"""
    shown = box.run(f"for name in {shlex.join(names)}; do {show}; done").output if names else ""
    return "\n\n".join(["Files in /work:", listed, *([lead, shown] if shown else [])])


def _readable(verify: Callable[[str], Check]) -> Callable[[str], Check]:
    """โมเดลตัวเล็กเผลอตอบเป็นอังกฤษหรือมีคำจีนปน ให้เขียนใหม่หนึ่งครั้งก่อนที่คนจะได้อ่าน"""
    asked = False
    before = ""

    def check(text: str) -> Check:
        nonlocal asked, before
        text, before = carried(text, before), ""
        told = f"{prose(text)} {field('WHY', text)}".strip()
        words = STRANGE.findall(told)
        found_nothing = "none" in (field("TEST", text).lower(), field("TRY", text).lower())
        if asked or found_nothing or not told or (THAI.search(told) and not words):
            return verify(text)
        asked, before = True, text
        wrong = f"cannot read {', '.join(dict.fromkeys(words))}" if words else "will read this"
        return Check(False, f"{UNREADABLE} {wrong}. Send the same last reply again, all in Thai.")

    return check


def work(
    bench: Bench,
    actor: str,
    model: Model,
    task: str,
    system: str,
    box: Sandbox,
    verify: Callable[[str], Check],
    max_steps: int,
    about: Sequence[str] = (),
    run: Callable[[str], CommandResult] | None = None,
    proofread: bool = True,
) -> Outcome:
    if THAI.search(task) and not STRANGE.search(task):
        # โมเดลตัวเล็กมักเผลอตอบเป็นอังกฤษ ถ้าไม่บอกชื่อภาษาตรงๆ
        system += (
            "\n\nWrite everything that people will read in Thai. Apart from names in the code, "
            "do not mix in words from other languages."
        )
        verify = _readable(verify) if proofread else verify
    system = system.replace(HOW, model.manner.how).replace(NOTHING, model.manner.nothing)
    message = f"{task}\n\n{_look(box, about)}"
    bench.record(actor, "begin", {"model": model.name, "system": system, "message": message})
    return solve(
        message,
        model,
        run or box.run,
        verify,
        system=system,
        meter=bench.meter,
        max_steps=max_steps,
        on_event=lambda kind, data: bench.record(actor, kind, data),
    )
