"""งานแก้บั๊ก: เล่าอาการมา ได้เทสต์ที่ล้มเพราะบั๊กนั้น แล้วแข่งกันแก้จนเทสต์ผ่าน"""

from __future__ import annotations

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
from .sandbox import Sandbox, snapshot
from .session import Job, JobError, Listen, Result, compete, open_run, preparing

# คนโอเคส่งข้อความว่างกลับมา ไม่โอเคก็บอกว่าอยากให้แก้อะไร
Approve = Callable[[Proof], str]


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
            goal = BugGoal(lab, bug, job.protect, commands, proof.output, proof, warning)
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
    ) -> None:
        super().__init__(lab)
        self.commands = tuple(commands)
        self.proof = proof
        self._bug = bug
        self._failing = failing
        self._warning = warning
        self.base = (proof.patch,) if proof else ()
        covered = tuple(f"{path.rstrip('/')}/" for path in protect)
        tests = proof.files if proof else ()
        self.off_limits = (*protect, *(name for name in tests if not name.startswith(covered)))

    def assignment(self, number: int, reviewed: bool) -> tuple[str, str]:
        system = prompts.fixer(number, self.commands, self.off_limits, reviewed, self.lab)
        failing = f"This command fails right now because of it:\n\n{self._failing}"
        return system, f"{self._bug}\n\n{failing}"

    def check(self, patch: bytes, found: Sequence[Proof], settled: Sequence[Proof]) -> Finding:
        verdict = self.lab.check(self.commands, *self.base, patch)
        if not verdict.ok:
            lead = (
                "Your changes were applied to a clean copy of the repository and the check failed:"
            )
            return Finding(False, f"{lead}\n{verdict.output}")
        again = {
            case: self.lab.check([case.command], *self.base, patch, case.patch) for case in found
        }
        failed = [case for case, result in again.items() if not result.ok]
        if failed:
            output = "\n\n".join(again[case].output for case in failed)
            return Finding(False, f"The reviewer's test still fails:\n{output}", tuple(failed))
        return Finding(True, verdict.output)

    def review(self, tag: str, patch: bytes, known: Sequence[Proof]) -> tuple[str, str]:
        diff = patch.decode(errors="replace")[:DIFF_LIMIT]
        task = f"The bug report:\n\n{self._bug}\n\nThe fix:\n\n{diff}"
        return prompts.critic(tag, self.lab), task

    def read_case(self, text: str, box: Sandbox, tag: str, patch: bytes) -> Proof | Check | None:
        if field("TEST", text).lower() == "none":
            return None
        proof = _check_proof(self.lab, box, text, [*self.base, patch])
        if isinstance(proof, Proof) and not all(tag in name for name in proof.files):
            return Check(False, f"Put the test in a file with `{tag}` in its name.")
        return proof

    def object(self, case: Proof, found: Sequence[Proof], box: Sandbox) -> str:
        return (
            f"The checks pass, but a reviewer found a case that still goes wrong: {case.note}\n\n"
            f"Their test, which fails on your version:\n\n{case.patch.decode(errors='replace')}\n\n"
            f"{case.output}\n\nFix the code if the reviewer is right. If the test expects the "
            "wrong thing, leave the code as it is and add a line `DISPUTE: <why>` above TASK_DONE."
        )

    def finish(self, winner: Repair, kept: Sequence[Proof]) -> bytes:
        return self.lab.combine(*self.base, *(case.patch for case in kept), winner.patch)

    def evidence(self, winner: Repair) -> list[str]:
        lines = [f"`{command}` ผ่านในสำเนาสะอาดของ repo" for command in self.commands]
        if self.proof:
            files = ", ".join(f"`{file}`" for file in self.proof.files)
            lines.insert(0, f"เพิ่มเทสต์ {files} ซึ่งล้มก่อนแก้และผ่านหลังแก้")
        if self._warning:
            lines.append(f"**ระวัง** {self._warning} เลยยืนยันไม่ได้ว่าส่วนอื่นไม่พังไปด้วย")
        return lines


def write_test(
    bench: Bench, lab: Lab, bug: str, model: Model, suite: str, approve: Approve
) -> tuple[Proof, str] | None:
    """ให้ AI เขียนเทสต์ที่จับบั๊ก คืนเทสต์กับคำสั่งรันเทสต์ทั้งหมด หรือ None ถ้าทำไม่ได้"""
    accepted: tuple[Proof, str] | None = None

    with lab.box() as box:

        def verify(text: str) -> Check:
            nonlocal accepted
            proof = _check_proof(lab, box, text)
            if isinstance(proof, Check):
                return proof
            whole = suite or field("SUITE", text)
            whole = "" if whole.lower() == "none" else whole
            bench.record("tester", "proof", show(proof) | {"suite": whole})
            wish = approve(proof)
            bench.record("tester", "answer", {"wish": wish})
            if wish:
                return Check(False, f"The person who reported the bug wants a change: {wish}")
            accepted = proof, whole
            return Check(True, proof.output, proof.patch)

        work(bench, "tester", model, bug, prompts.tester(lab), box, verify, bench.max_steps)
    return accepted


def _check_proof(lab: Lab, box: Sandbox, text: str, fixed: Sequence[bytes] = ()) -> Proof | Check:
    """เทสต์ที่โมเดลส่งมาต้องเป็นไฟล์ใหม่ รันได้ และล้มจริงในสำเนาสะอาด"""
    command = field("TEST", text)
    if not command:
        return Check(False, "Add a line `TEST: <command>` that runs only the new test.")
    if edited := box.edited():
        return Check(False, f"Undo your changes to existing files: {', '.join(edited)}")
    patch = box.diff()
    if not patch:
        return Check(False, "There is no new test file yet.")
    verdict = lab.check([command], *fixed, patch)
    if verdict.ok:
        return Check(False, f"That test passes, so it does not show a bug:\n{verdict.output}")
    if verdict.could_not_run:
        return Check(False, f"The TEST command cannot run in a clean copy:\n{verdict.output}")
    note = field("WHY", text) or prose(text)
    return Proof(command, verdict.output, note, patch, box.changed())
