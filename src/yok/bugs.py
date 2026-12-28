"""งานแก้บั๊ก: เล่าอาการมา ได้เทสต์ที่ล้มเพราะบั๊กนั้น แล้วแข่งกันแก้จนเทสต์ผ่าน"""

from __future__ import annotations

import re
import shlex
import threading
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from . import prompts
from .agents import (
    DIFF_LIMIT,
    Bench,
    Finding,
    Goal,
    ModelFor,
    Proof,
    Repair,
    field,
    prose,
    show,
    work,
)
from .lab import Lab
from .loop import Check, Model
from .prepare import prepare
from .sandbox import Sandbox, SandboxError, snapshot
from .session import Job, JobError, Listen, Result, compete, open_run, preparing

# เทสต์ที่ล้มตั้งแต่ยังไม่ได้เช็กอะไร ไม่ได้บอกว่าโค้ดมีบั๊ก
NEVER_RAN = re.compile(
    r"ImportError|ModuleNotFoundError|SyntaxError|IndentationError|ERROR collecting"
    r"|error (?:CS|MSB|NU)\d+|no tests ran|Ran 0 tests|No test (?:is available|matches)"
)

APPEALS = 2  # ให้คนเขียนเทสต์กลับมาดูใหม่ได้กี่ครั้งต่องาน

# คนโอเคส่งข้อความว่างกลับมา ไม่โอเคก็บอกว่าอยากให้แก้อะไร
Approve = Callable[[Proof], str]
# (ใครเถียง, เทสต์ที่ถูกเถียง, เหตุผล) คืนเทสต์ที่คนเขียนดูใหม่แล้ว
Rewrite = Callable[[str, Proof, str], Proof | None]


@dataclass(frozen=True, kw_only=True)
class BugJob(Job):
    bug: str = ""  # เล่าอาการเป็นภาษาคน
    test: str = ""  # คำสั่งรันเทสต์ทั้งหมดของ repo
    protect: tuple[str, ...] = ()
    image: str | None = None
    setup: str | None = None  # คำสั่งลงของที่ repo ต้องใช้ None คือดูเอาจากไฟล์ใน repo
    network: bool = False


def run(job: BugJob, model_for: ModelFor, approve: Approve, listen: Listen) -> Result:
    if not (job.bug or job.test):
        raise JobError("บอกอาการของบั๊ก หรือใส่ --test อย่างน้อยหนึ่งอย่าง")
    files = snapshot(job.repo, skip=job.out.resolve())
    image = prepare(job.repo, files, job.image, job.setup, preparing(listen))
    with Lab(files, image, network=job.network) as lab:
        baseline = lab.check([job.test]) if job.test else None
        if baseline and baseline.could_not_run:
            raise JobError(f"รันคำสั่งเทสต์ไม่ได้ในคอนเทนเนอร์\n{baseline.output}")
        if baseline and baseline.ok and not job.bug:
            raise JobError("เทสต์ผ่านอยู่แล้ว บอกอาการของบั๊กมาด้วย แล้วมันจะเขียนเทสต์ให้เอง")

        bug = job.bug or prompts.DEFAULT_TASK
        with open_run(job, listen, "bug", bug) as run_:
            if baseline and not baseline.ok:
                goal = BugGoal(lab, bug, job.protect, [job.test], baseline.output)
                return compete(job, goal, run_, model_for)

            written = write_test(run_.bench, lab, bug, model_for("tester"), job.test, approve)
            if not written:
                raise JobError("เขียนเทสต์ที่จับบั๊กนี้ไม่ได้ ลองเล่าอาการให้ละเอียดขึ้น เช่น ใส่ตัวเลขจริง")
            proof, suite = written
            commands, warning = [proof.command], ""
            if suite:
                # เทสต์เดิมใช้ตัดสินได้ก็ต่อเมื่อมันผ่านอยู่ก่อนแล้ว
                usable = (baseline or lab.check([suite])).ok
                run_.record("job", "suite", {"command": suite, "ok": usable})
                if usable:
                    commands.append(suite)
                else:
                    warning = f"เทสต์เดิม `{suite}` ล้มอยู่ก่อนแล้ว"
            else:
                warning = "ไม่มีเทสต์เดิม"

            def rewrite(actor: str, test: Proof, reason: str) -> Proof | None:
                run_.record(actor, "appeal", {"answer": reason})
                tester = model_for("tester")
                again = write_test(run_.bench, lab, bug, tester, suite, approve, (test, reason))
                changed = again is not None and again[0].patch != test.patch
                run_.record(actor, "appealed", {"changed": changed})
                return again[0] if again else None

            goal = BugGoal(lab, bug, job.protect, commands, proof.output, proof, warning, rewrite)
            return compete(job, goal, run_, model_for)


class BugGoal(Goal):
    def __init__(
        self,
        lab: Lab,
        bug: str,
        protect: Sequence[str],
        commands: Sequence[str],
        failing: str,
        proof: Proof | None = None,
        warning: str = "",
        rewrite: Rewrite | None = None,
    ) -> None:
        super().__init__(lab)
        self._commands = tuple(commands)
        self._bug = bug
        self._failing = failing
        self._warnings = [f"{warning} เลยยืนยันไม่ได้ว่าส่วนอื่นไม่พังไปด้วย"] if warning else []
        self._protect = tuple(protect)
        self._doubted: set[bytes] = set()
        self._rewrite = rewrite
        self._appeals = 0
        self._lock = threading.Lock()  # หลายตัวอาจเถียงเรื่องเทสต์พร้อมกัน
        self.proof: Proof | None = None
        if proof:
            self._adopt(proof)

    def _adopt(self, proof: Proof) -> None:
        """ใช้เทสต์นี้เป็นเกณฑ์"""
        self.proof = proof
        self.base = (proof.patch,)
        self._commands = (proof.command, *self._commands[1:])
        covered = tuple(f"{path.rstrip('/')}/" for path in self._protect)
        tests = (name for name in proof.files if not name.startswith(covered))
        self.off_limits = tuple(dict.fromkeys([*self._protect, *self.off_limits, *tests]))

    def appeal(self, actor: str, reason: str, box: Sandbox) -> str:
        with self._lock:
            old = self.proof
            if not old or not self._rewrite or self._appeals == APPEALS:
                return ""
            self._appeals += 1
            new = self._rewrite(actor, old, reason)
            if not new or new.patch == old.patch:
                why = f" {new.note}" if new else ""
                return f"The test writer looked again and says that the test is right.{why}"
            self._adopt(new)
            self._warnings.append(f"เทสต์ถูกแก้ระหว่างทาง ดูให้ดีว่ายังตรงกับบั๊ก เพราะคนแก้บอกว่า {reason}")
            self.handed = tuple(dict.fromkeys([*self.handed, *old.files, *new.files]))
        box.run(f"git rm -qrf --ignore-unmatch -- {shlex.join(old.files)}")
        box.apply(new.patch)
        return "You were right about the test. It has been corrected, also in your copy."

    def assignment(self, number: int, reviewed: bool) -> tuple[str, str]:
        system = prompts.fixer(number, self._commands, self.off_limits, reviewed, self.lab)
        failing = f"This command fails right now because of it:\n\n{self._failing}"
        return system, f"{self._bug}\n\n{failing}"

    def check(self, patch: bytes, found: Sequence[Proof], settled: Sequence[Proof]) -> Finding:
        with self._lock:  # ถ้าคนเขียนเทสต์กำลังดูเทสต์ใหม่อยู่ รอใช้อันที่เขาเลือก
            commands, base = self._commands, self.base
        verdict = self.lab.check(commands, *base, patch)
        if not verdict.ok:
            lead = (
                "Your changes were applied to a clean copy of the repository and the check failed:"
            )
            return Finding(False, f"{lead}\n{verdict.output}")
        again = {case: self.lab.check([case.command], *base, patch, case.patch) for case in found}
        failed = [case for case, result in again.items() if not result.ok]
        if failed:
            output = "\n\n".join(again[case].output for case in failed)
            return Finding(False, f"The reviewer's test still fails:\n{output}", tuple(failed))
        return Finding(True, verdict.output)

    def review(self, tag: str, patch: bytes, known: Sequence[Proof]) -> tuple[str, str]:
        diff = patch.decode(errors="replace")[:DIFF_LIMIT]
        passing = "\n".join(f"    {command}" for command in self._commands)
        task = (
            f"The bug report:\n\n{self._bug}\n\nThe fix:\n\n{diff}\n\n"
            f"With the fix these pass, so there is no need to run them again:\n\n{passing}"
        )
        return prompts.critic(tag, self.lab), task

    def read_case(self, text: str, box: Sandbox, tag: str, patch: bytes) -> Proof | Check | None:
        if field("TEST", text).lower() == "none":
            return None
        return _check_proof(self.lab, box, text, self._doubted, [*self.base, patch], tag)

    def object(self, case: Proof, found: Sequence[Proof], box: Sandbox) -> str:
        try:
            box.apply(case.patch)
        except SandboxError:
            pass  # มีไฟล์ชื่อนี้อยู่แล้ว ไม่เป็นไร ตอนตรวจใช้ของตัวจับผิดเสมอ
        return (
            f"The checks pass, but a reviewer found a case that still goes wrong: {case.note}\n\n"
            f"Their test is in your copy now, as {', '.join(case.files)}:\n\n"
            f"{case.patch.decode(errors='replace')}\n\n"
            f"It fails on your version:\n\n{case.output}\n\n"
            "Fix the code if the reviewer is right, and leave the test alone. If the test expects "
            "the wrong thing, leave the code as it is and add a line `DISPUTE: <why>` above "
            "TASK_DONE."
        )

    def finish(self, winner: Repair, kept: Sequence[Proof]) -> bytes:
        return self.lab.combine(*self.base, *(case.patch for case in kept), winner.patch)

    def evidence(self, winner: Repair) -> list[str]:
        lines = [f"`{command}` ผ่านในสำเนาสะอาดของ repo" for command in self._commands]
        if self.proof:
            files = ", ".join(f"`{file}`" for file in self.proof.files)
            lines.insert(0, f"เพิ่มเทสต์ {files} ซึ่งล้มก่อนแก้และผ่านหลังแก้")
        return [*lines, *(f"**ระวัง** {warning}" for warning in self._warnings)]


def write_test(
    bench: Bench,
    lab: Lab,
    bug: str,
    model: Model,
    suite: str,
    approve: Approve,
    earlier: tuple[Proof, str] | None = None,
) -> tuple[Proof, str] | None:
    """ให้ AI เขียนเทสต์ที่จับบั๊ก คืนเทสต์กับคำสั่งรันเทสต์ทั้งหมด หรือ None ถ้าทำไม่ได้

    earlier คือเทสต์ที่เคยเขียนไว้กับเหตุผลที่คนแก้บอกว่ามันผิด ให้ดูใหม่ว่าต้องแก้ไหม
    """
    accepted: tuple[Proof, str] | None = None
    doubted: set[bytes] = set()
    task = bug

    with lab.box() as box:
        if earlier:
            old, reason = earlier
            box.apply(old.patch)
            files = ", ".join(old.files)
            task = prompts.SECOND_LOOK.format(
                bug=bug, files=files, command=old.command, reason=reason
            )

        def verify(text: str) -> Check:
            nonlocal accepted
            proof = _check_proof(lab, box, text, doubted)
            if isinstance(proof, Check):
                return proof
            whole = suite or field("SUITE", text)
            whole = "" if whole.lower() == "none" else whole
            if earlier and proof.patch == earlier[0].patch:  # ยืนยันอันเดิม ไม่ต้องถามคนซ้ำ
                accepted = proof, whole
                return Check(True, proof.output, proof.patch)
            bench.record("tester", "proof", show(proof) | {"suite": whole})
            wish = approve(proof)
            bench.record("tester", "answer", {"wish": wish})
            if wish:
                return Check(False, f"The person who reported the bug wants a change: {wish}")
            accepted = proof, whole
            return Check(True, proof.output, proof.patch)

        work(bench, "tester", model, task, prompts.tester(lab), box, verify, bench.max_steps)
    return accepted


def _check_proof(
    lab: Lab,
    box: Sandbox,
    text: str,
    doubted: set[bytes],
    fixed: Sequence[bytes] = (),
    tag: str = "",
) -> Proof | Check:
    """เทสต์ที่โมเดลส่งมาต้องเป็นไฟล์ใหม่ รันได้ และล้มจริงในสำเนาสะอาด

    doubted คือเทสต์ที่เคยถูกถามกลับไปแล้วว่าแน่ใจไหม tag คือคำที่ต้องมีในชื่อไฟล์
    """
    command = field("TEST", text)
    if not command:
        return Check(False, "Add a line `TEST: <command>` that runs only the new test.")
    # คำสั่งที่เขียนผิด เช่นลืมปิดเครื่องหมายคำพูด ก็ล้มเหมือนเทสต์ล้ม แต่แก้โค้ดยังไงก็ไม่มีวันผ่าน
    for name in ("TEST", "SUITE"):
        syntax = box.run(f"bash -n -c {shlex.quote(field(name, text))}")
        if syntax.exit_code:
            return Check(
                False,
                f"The {name} command is not valid:\n{syntax.output}\nGive one line that runs a "
                "test file. If there is no such file yet, send a bash block that writes it first.",
            )
    if edited := box.edited():
        return Check(False, f"Undo your changes to existing files: {', '.join(edited)}")
    # ไฟล์ที่ลองเล่นระหว่างทางไม่เกี่ยว ถ้าเทสต์ต้องใช้ไฟล์พวกนั้นจริงจะรันในสำเนาสะอาดไม่ได้เอง
    files = [name for name in box.changed() if tag in name]
    patch = box.diff(exclude=[name for name in box.changed() if tag not in name])
    if not patch:
        named = f" with `{tag}` in its name" if tag else ""
        return Check(
            False,
            f"There is no new test file{named} yet. Nothing in a last reply is run. Send one bash "
            "block that writes the test and runs it, see it fail, and send the last reply after.",
        )
    verdict = lab.check([command], *fixed, patch)
    if verdict.ok:
        return Check(
            False,
            "That command ends with exit code 0, so the test passes and shows no bug. If something "
            f"in it did fail, use a command that says so in its exit code.\n{verdict.output}",
        )
    if verdict.could_not_run:
        return Check(False, f"The TEST command cannot run in a clean copy:\n{verdict.output}")
    # คนเขียนเทสต์ยืนยันได้ว่า error นี้คือบั๊กจริง เพราะมีคนดูต่อ ส่วนตัวจับผิดไม่มีใครดูต่อ
    if NEVER_RAN.search(verdict.output) and (tag or patch not in doubted):
        doubted.add(patch)
        next_ = (
            f"Only new files with `{tag}` in their name are kept, so the test cannot use others."
            if tag
            else "If this error is the bug itself, send the same last reply again."
        )
        return Check(
            False,
            "That test breaks before it checks anything, so it does not show a bug. Fix the test. "
            f"{next_}\n{verdict.output}",
        )
    note = field("WHY", text) or prose(text)
    return Proof(command, verdict.output, note, patch, tuple(files))
