"""สามบทบาทของ AI: คนเขียนเทสต์ คนแก้ และตัวจับผิด ทุกตัววิ่งบน loop เดียวกัน"""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

from . import prompts
from .lab import STEP_TIMEOUT, Lab
from .loop import DONE, Check, Meter, Model, Outcome, solve
from .sandbox import Sandbox

CRITIC_STEPS = 12
DIFF_LIMIT = 20_000

FIELDS = ("TEST", "SUITE", "WHY", "DISPUTE")


@dataclass(frozen=True)
class Proof:
    """เทสต์ที่ล้มเพราะบั๊ก มาจากคนเขียนเทสต์หรือตัวจับผิดก็ได้"""

    patch: bytes
    files: tuple[str, ...]
    command: str
    output: str  # ผลตอนที่ยังล้ม
    note: str  # คำอธิบายให้คนอ่าน


@dataclass(frozen=True)
class Dispute:
    """เรื่องที่ตัวจับผิดกับคนแก้เห็นไม่ตรงกัน เก็บไว้ให้คนตัดสิน"""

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

    lab: Lab
    meter: Meter
    record: Callable[[str, str, dict[str, Any]], None]  # (ใคร, เกิดอะไร, รายละเอียด)
    bug: str
    protect: tuple[str, ...] = ()
    max_steps: int = 30


def field(name: str, text: str) -> str:
    """อ่านค่าจากบรรทัดแบบ `TEST: คำสั่ง` ที่โมเดลเขียนไว้ท้ายข้อความ"""
    found = re.search(rf"^[ \t>*-]*{name}:(.+)$", text, re.MULTILINE)
    if not found:
        return ""
    return re.sub(r"^\*+", "", found.group(1).strip()).strip().strip("`").strip()


def prose(text: str) -> str:
    """ข้อความของโมเดลที่ตัดบรรทัดสำหรับโปรแกรมออกแล้ว"""
    text = re.sub(rf"^[ \t>*-]*(?:{'|'.join(FIELDS)}):.*$", "", text, flags=re.MULTILINE)
    return re.sub(r"\n{3,}", "\n\n", DONE.sub("", text)).strip()


def write_test(
    bench: Bench, model: Model, suite: str, approve: Callable[[Proof], str]
) -> tuple[Proof, str] | None:
    """ให้ AI เขียนเทสต์ที่จับบั๊ก คืนเทสต์กับคำสั่งรันเทสต์ทั้งหมด หรือ None ถ้าทำไม่ได้

    approve ส่งข้อความว่างกลับมาถ้าคนโอเค หรือบอกว่าอยากให้แก้อะไร
    """
    accepted: tuple[Proof, str] | None = None

    with bench.lab.box() as box:

        def verify(text: str) -> Check:
            nonlocal accepted
            proof = _check_proof(bench, box, text)
            if isinstance(proof, Check):
                return proof
            whole = suite or field("SUITE", text)
            whole = "" if whole.lower() == "none" else whole
            bench.record("tester", "proof", _show(proof) | {"suite": whole})
            wish = approve(proof)
            bench.record("tester", "answer", {"wish": wish})
            if wish:
                return Check(False, f"The person who reported the bug wants a change: {wish}")
            accepted = proof, whole
            return Check(True, proof.output, proof.patch)

        system = prompts.tester(bench.lab.network, STEP_TIMEOUT)
        _work(bench, "tester", model, bench.bug, system, box, verify, bench.max_steps)
    return accepted


def fix(
    bench: Bench,
    number: int,
    model_for: Callable[[str], Model],
    commands: Sequence[str],
    failing: str,
    proof: Proof | None = None,
    critic_rounds: int = 0,
) -> Repair:
    """ให้ AI หนึ่งตัวแก้จน commands ผ่านหมดในสำเนาสะอาด และตัวจับผิดหาที่ผิดไม่เจอ"""
    actor = f"fixer-{number}"
    model = model_for(actor)
    base = [proof.patch] if proof else []
    tests = proof.files if proof else ()
    covered = tuple(f"{path.rstrip('/')}/" for path in bench.protect)
    off_limits = (*bench.protect, *(name for name in tests if not name.startswith(covered)))
    found: list[Proof] = []
    disputes: list[Dispute] = []
    rounds = 0

    with bench.lab.box(*base) as box:

        def verify(text: str) -> Check:
            nonlocal rounds
            patch = box.diff(exclude=off_limits)
            ignored = box.changed(off_limits)
            verdict = bench.lab.check(commands, *base, patch)
            if not verdict.ok:
                dropped = f"\nEdits to these files were dropped: {', '.join(ignored)}"
                return Check(
                    False,
                    "Your changes were applied to a clean copy of the repository and the check "
                    f"failed:\n{verdict.output}{dropped if ignored else ''}",
                    patch,
                    ignored,
                )

            # เรื่องที่ตัวจับผิดเคยเจอต้องหายจริง หรือไม่ก็ต้องเถียงมาว่าทำไมไม่ใช่
            answer = field("DISPUTE", text) if text else "ครบเพดานก่อนจะได้แก้เรื่องนี้"
            for case in list(found):
                again = bench.lab.check([case.command], *base, patch, case.patch)
                if again.ok:
                    continue
                if not answer:
                    return Check(
                        False, f"The reviewer's test still fails:\n{again.output}", patch, ignored
                    )
                found.remove(case)
                disputes.append(Dispute(case, answer))
                bench.record(actor, "dispute", {"why": case.note, "answer": answer})

            if text and rounds < critic_rounds and not bench.meter.empty:
                rounds += 1
                bench.record(actor, "passed", {"output": verdict.output})
                known = [*found, *(dispute.proof for dispute in disputes)]
                case = _challenge(bench, number, rounds, model_for, [*base, patch], known)
                if case:
                    found.append(case)
                    return Check(False, _objection(case), patch, ignored)
            return Check(True, verdict.output, patch, ignored)

        system = prompts.fixer(
            number, commands, off_limits, critic_rounds > 0, bench.lab.network, STEP_TIMEOUT
        )
        task = f"{bench.bug}\n\nThis command fails right now because of it:\n\n{failing}"
        outcome = _work(bench, actor, model, task, system, box, verify, bench.max_steps)
        lines = box.lines(exclude=off_limits)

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
    number: int,
    round_: int,
    model_for: Callable[[str], Model],
    fixed: Sequence[bytes],
    known: Sequence[Proof],
) -> Proof | None:
    """ให้ตัวจับผิดหาเคสที่โค้ดซึ่งแก้แล้วยังพัง คืน None ถ้าหาไม่เจอ"""
    actor = f"critic-{number}"
    tag = f"review_{number}_{round_}"
    case: Proof | None = None

    with bench.lab.box(*fixed) as box:

        def verify(text: str) -> Check:
            nonlocal case
            if field("TEST", text).lower() == "none":
                return Check(True, "")
            proof = _check_proof(bench, box, text, fixed)
            if isinstance(proof, Check):
                return proof
            if not all(tag in name for name in proof.files):
                return Check(False, f"Put the test in a file with `{tag}` in its name.")
            case = proof
            return Check(True, proof.output, proof.patch)

        diff = fixed[-1].decode(errors="replace")[:DIFF_LIMIT]
        task = f"The bug report:\n\n{bench.bug}\n\nThe fix:\n\n{diff}"
        if known:
            earlier = "\n".join(f"- {proof.note}" for proof in known)
            task += f"\n\nAlready reported, so look for something else:\n{earlier}"
        system = prompts.critic(tag, bench.lab.network, STEP_TIMEOUT)
        _work(bench, actor, model_for(actor), task, system, box, verify, CRITIC_STEPS)

    if case:
        bench.record(f"fixer-{number}", "caught", _show(case))
    else:
        bench.record(f"fixer-{number}", "cleared", {})
    return case


def _check_proof(
    bench: Bench, box: Sandbox, text: str, fixed: Sequence[bytes] = ()
) -> Proof | Check:
    """เทสต์ที่โมเดลส่งมาต้องเป็นไฟล์ใหม่ รันได้ และล้มจริงในสำเนาสะอาด"""
    command = field("TEST", text)
    if not command:
        return Check(False, "Add a line `TEST: <command>` that runs only the new test.")
    if edited := box.edited():
        return Check(False, f"Undo your changes to existing files: {', '.join(edited)}")
    patch = box.diff()
    if not patch:
        return Check(False, "There is no new test file yet.")
    verdict = bench.lab.check([command], *fixed, patch)
    if verdict.ok:
        return Check(False, f"That test passes, so it does not show a bug:\n{verdict.output}")
    if verdict.could_not_run:
        return Check(False, f"The TEST command cannot run in a clean copy:\n{verdict.output}")
    note = field("WHY", text) or prose(text)
    return Proof(patch, box.changed(), command, verdict.output, note)


def _objection(case: Proof) -> str:
    return (
        f"The checks pass, but a reviewer found a case that still goes wrong: {case.note}\n\n"
        f"Their test, which fails on your version:\n\n{case.patch.decode(errors='replace')}\n\n"
        f"{case.output}\n\nFix the code if the reviewer is right. If the test expects something "
        "wrong, leave the code as it is and add a line `DISPUTE: <why>` above TASK_DONE."
    )


def _show(proof: Proof) -> dict[str, Any]:
    return {
        "note": proof.note,
        "command": proof.command,
        "files": list(proof.files),
        "output": proof.output,
        "patch": proof.patch.decode(errors="replace"),
    }


def _work(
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
