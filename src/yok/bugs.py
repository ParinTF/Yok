"""งานแก้บั๊กกับงานเพิ่มของใหม่: เล่ามา ได้เทสต์ที่ล้มเพราะยังไม่ได้ทำ แล้วแข่งกันทำจนเทสต์ผ่าน"""

from __future__ import annotations

import re
import shlex
import threading
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from functools import partial

from . import promises, prompts
from .agents import (
    DIFF_LIMIT,
    STRANGE,
    THAI,
    Bench,
    Finding,
    Goal,
    ModelFor,
    Proof,
    Repair,
    field,
    fields,
    prose,
    show,
    touched,
    work,
)
from .lab import Lab
from .loop import Check, Model
from .prepare import prepare
from .sandbox import Sandbox, SandboxError, snapshot
from .session import Job, JobError, Listen, Result, Run, compete, open_run, preparing

# เทสต์ที่ล้มตั้งแต่ยังไม่ได้เช็กอะไร ไม่ได้บอกว่าโค้ดมีบั๊ก
NEVER_RAN = re.compile(
    r"ImportError|ModuleNotFoundError|SyntaxError|IndentationError|ERROR collecting"
    r"|error (?:CS|MSB|NU)\d+|no tests ran|Ran 0 tests|No test (?:is available|matches)"
    r"|Cannot find (?:module|package)|error TS\d+|No test files found|No tests found|^# tests 0$"
    r"|\[(?:build|setup) failed\]|no test files|no tests to run",
    re.MULTILINE,
)

# คำสั่งที่ไปไม่ถึงเทสต์เลย ต่อให้ทำของใหม่เสร็จก็ยังล้มเหมือนเดิม
WRONG_COMMAND = re.compile(r"error MSB(?:10\d\d|4025)|Ran 0 tests|no tests ran")

# ไฟล์เทสต์ตามที่แต่ละภาษานิยมตั้งชื่อ เช่น tests/x.py, x.test.ts, x_test.go, ShopTests/X.cs
TEST_FILE = re.compile(r"(?:^|/)tests?(?:/|_|\.)|[._]test\.|Tests?(?:/|\.cs)|(?:^|/)__tests__/")
A_FILE = re.compile(r"[\w./-]*\w\.[a-z]{1,6}\b")  # เช่น shop/pay.py
A_CALL = re.compile(r"\b([A-Za-z_]\w*)\(")  # เช่น split(total, months)

APPEALS = 5  # ให้คนเขียนเทสต์กลับมาดูใหม่ได้กี่ครั้งต่องาน
REFUSALS = 2  # ถ้ามันยืนยันของเดิมครบเท่านี้แล้ว ก็ไม่ถามซ้ำอีก
TRIALS = 2  # ให้คนเขียนเทสต์ลองเทสต์ที่แก้แล้วกับงานของคนแก้ได้กี่ครั้ง
PLAN_STEPS = 8  # ตกลงชื่อไม่ควรใช้หลายรอบ ทุกทีมรออยู่

# คนโอเคส่งข้อความว่างกลับมา ไม่โอเคก็บอกว่าอยากให้แก้อะไร None คือไม่ได้ถามใคร
Approve = Callable[[Proof], str | None]
# (ใครเถียง, เทสต์ที่ถูกเถียง, เหตุผล, งานของคนที่เถียง) คืนเทสต์ที่คนเขียนดูใหม่แล้ว
Rewrite = Callable[[str, Proof, str, bytes], Proof | None]


def unasked(proof: Proof) -> None:
    """ใช้เทสต์ที่ AI เขียนเลยโดยไม่มีคนดูก่อน"""


@dataclass(frozen=True, kw_only=True)
class BugJob(Job):
    bug: str = ""  # เล่าอาการของบั๊ก หรือของใหม่ที่อยากได้
    new: bool = False  # ขอของใหม่ ไม่ได้แจ้งว่ามีอะไรพัง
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
        with open_run(job, listen, "add" if job.new else "bug", bug) as run_:
            if baseline and not baseline.ok:
                goal = BugGoal(lab, bug, job.protect, [job.test], baseline.output)
                return compete(job, goal, run_, model_for)

            write = partial(write_test, run_.bench, lab, bug, new=job.new, approve=approve)
            written = write(model_for("tester"), job.test)
            if not written:
                missing = "บอกว่างานนี้เสร็จเมื่อไหร่" if job.new else "จับบั๊กนี้"
                raise JobError(f"เขียนเทสต์ที่{missing}ไม่ได้ ลองเล่าให้ละเอียดขึ้น เช่น ใส่ตัวเลขจริง")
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

            def rewrite(actor: str, test: Proof, reason: str, built: bytes) -> Proof | None:
                run_.record(actor, "appeal", {"answer": reason})
                again = write(model_for("tester"), suite, earlier=(test, reason, built))
                changed = again is not None and not _same(again[0], test)
                run_.record(actor, "appealed", {"changed": changed})
                return again[0] if again else None

            goal = BugGoal(
                lab, bug, job.protect, commands, proof.output, proof, warning, rewrite, job.new
            )
            return compete(job, goal, run_, model_for)


@contextmanager
def opened(
    job: BugJob, listen: Listen, kind: str = "", teams: Sequence[int] = ()
) -> Iterator[tuple[Run, Lab]]:
    """เตรียมเครื่องและเปิดสมุดจด"""
    files = snapshot(job.repo, skip=job.out.resolve())
    image = prepare(job.repo, files, job.image, job.setup, preparing(listen))
    kind = kind or ("add" if job.new else "bug")
    with (
        Lab(files, image, network=job.network) as lab,
        open_run(job, listen, kind, job.bug, teams) as run_,
    ):
        yield run_, lab


def plan(job: BugJob, model: Model, listen: Listen) -> tuple[str, list[str]]:
    """วางแผนเป็นงานเดี่ยว ก่อนส่งให้ทีมที่อยู่คนละเครื่อง"""
    with opened(job, listen, "plan") as (run_, lab):
        told, names = settle(run_.bench, lab, job.bug, model)
        run_.record("job", "finish", {"solved": bool(names), "summary": told, "names": names})
        return told, names


def settle(bench: Bench, lab: Lab, wish: str, model: Model) -> tuple[str, list[str]]:
    """ตกลงชื่อของสิ่งที่จะเพิ่มก่อนแยกกันทำ ไม่งั้นเทสต์ของทีมหนึ่งจะเรียกของอีกทีมไม่เจอ

    คืนสิ่งที่จะได้เป็นภาษาคน กับชื่อที่ตกลงกัน ถ้าไม่มีชื่อเลย ทุกทีมก็ยังทำตามคำขอตรงๆ ได้
    """

    def names(text: str) -> list[str]:
        """ชื่อที่ไม่ใช่ของเทสต์ เพราะถ้าทุกทีมเขียนเทสต์เหมือนกันก็สอบกันเองไม่ได้"""
        # บางโมเดลใส่ชื่อจริงแทนคำว่า NAME เช่น `split: shop/pay.py split(total)`
        guessed = [line for line in fields(r"[\w.]+", text, whole=True) if A_FILE.match(line)]
        named = [name for name in fields("NAME", text, whole=True) if name] or guessed
        return [name for name in named if not TEST_FILE.search("".join(A_FILE.findall(name)[:1]))]

    # ถ้าเปลี่ยนชื่อที่คนขอบอกมาเอง ทุกทีมจะผิดเหมือนกันหมดโดยไม่มีใครค้าน
    given = list(dict.fromkeys(A_CALL.findall(wish)))

    def verify(text: str) -> Check:
        agreed = "\n".join(names(text))
        if not agreed:
            lead = "Every new name needs a line of its own that starts with the word NAME, such as"
            return Check(False, f"{lead} `{prompts.PLANNED}`.")
        lost = [f"`{name}`" for name in given if not re.search(rf"\b{name}\b", agreed)]
        given.clear()  # เตือนครั้งเดียว บางทีเป็นชื่อของที่มีอยู่แล้ว
        if lost:
            told = f"The request gives the name {', '.join(lost)}"
            return Check(False, f"{told}. If that is something new, keep the name.")
        return Check(True, "")

    with lab.box() as box:
        system = prompts.planner(lab)
        # ทุกทีมรออยู่ จึงไม่ขอให้เขียนใหม่เพราะเรื่องภาษา แค่ไม่เอาบรรทัดที่คนอ่านไม่ออก
        said = work(
            bench.short(), "planner", model, wish, system, box, verify, PLAN_STEPS, proofread=False
        ).closing
    told = "\n".join(line for line in prose(said).splitlines() if not STRANGE.search(line))
    return told if THAI.search(told) or not THAI.search(wish) else "", names(said)


def agree(bug: str, names: Sequence[str]) -> str:
    """คำขอที่บอกชื่อซึ่งทุกทีมตกลงกันไว้ด้วย"""
    listed = "\n".join(f"- {name}" for name in names)
    return prompts.AGREED.format(request=bug, names=listed) if names else bug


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
        new: bool = False,
    ) -> None:
        super().__init__(lab)
        self._new = new
        self._commands = tuple(commands)
        self._bug = bug
        self._failing = failing
        self._warnings = [f"{warning} เลยยืนยันไม่ได้ว่าส่วนอื่นไม่พังไปด้วย"] if warning else []
        self._protect = tuple(protect)
        self._doubted: set[bytes] = set()
        self._rewrite = rewrite
        self._appeals = self._refusals = 0
        self._lock = threading.Lock()  # หลายตัวอาจเถียงเรื่องเทสต์พร้อมกัน
        self.proof: Proof | None = None
        if proof:
            self._adopt(proof)

    def _adopt(self, proof: Proof) -> None:
        """ใช้เทสต์นี้เป็นเกณฑ์"""
        self.proof = proof
        self.base = (proof.patch,)
        self.about = proof.files
        self._commands = (proof.command, *self._commands[1:])
        covered = tuple(f"{path.rstrip('/')}/" for path in self._protect)
        tests = (name for name in proof.files if not name.startswith(covered))
        self.off_limits = tuple(dict.fromkeys([*self._protect, *self.off_limits, *tests]))

    def appeal(self, actor: str, reason: str, patch: bytes, box: Sandbox) -> str:
        with self._lock:
            old = self.proof
            heard = self._appeals == APPEALS or self._refusals == REFUSALS
            if not old or not self._rewrite or heard:
                return ""
            self._appeals += 1
            new = self._rewrite(actor, old, reason, patch)
            if not new or _same(new, old):
                self._refusals += 1
                why = f" {new.note}" if new else ""
                return f"The test writer looked again and says that the test is right.{why}"
            self._adopt(new)
            self._warnings.append(f"เทสต์ถูกแก้ระหว่างทาง ดูให้ดีว่ายังตรงกับบั๊ก เพราะคนแก้บอกว่า {reason}")
            self.handed = tuple(dict.fromkeys([*self.handed, *old.files, *new.files]))
        box.run(f"git rm -qrf --ignore-unmatch -- {shlex.join(old.files)}")
        box.apply(new.patch)
        return (
            "You were right about the test. It has been corrected, also in your copy, and this "
            f"runs it now: {new.command}"
        )

    def assignment(self, number: int, reviewed: bool) -> tuple[str, str]:
        system = prompts.fixer(
            self._new, number, self._commands, self.off_limits, reviewed, self.lab
        )
        lead = "succeeds once it is done" if self._new else "fails right now because of it"
        task = f"{self._bug}\n\nThis command {lead}:\n\n{self._failing}"
        if said := self._promises():
            rule = prompts.KEPT_BY_NEW if self._new else prompts.KEPT_BY_FIX
            task += prompts.KEPT.format(rule=rule, listed=promises.listed(said))
        return system, task

    def _promises(self, changed: Sequence[str] = ()) -> list[promises.Promise]:
        """สิ่งที่คอมเมนต์ในโค้ดเดิมบอกไว้ ไม่นับที่คนแก้เขียนเพิ่มเอง"""
        files = self.lab.files
        code = [name for name in files.names if not TEST_FILE.search(name)]
        return promises.find(code, files.read, changed)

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

    def review(self, turn: int, tag: str, patch: bytes, known: Sequence[Proof]) -> tuple[str, str]:
        diff = patch.decode(errors="replace")[:DIFF_LIMIT]
        passing = "\n".join(f"    {command}" for command in self._commands)
        asked, made = ("request", "change") if self._new else ("bug report", "fix")
        task = (
            f"The {asked}:\n\n{self._bug}\n\nThe {made}:\n\n{diff}\n\n"
            f"With the {made} these pass, so there is no need to run them again:\n\n{passing}"
        )
        if said := self._promises(touched(patch)):
            numbers = promises.share(said, turn)
            task += prompts.PROMISED.format(listed=promises.listed(said), numbers=numbers)
        return prompts.critic(self._new, turn, tag, self.lab), task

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


def _same(one: Proof, other: Proof) -> bool:
    """เทสต์อันเดิมทั้งไฟล์และคำสั่ง บางทีไฟล์ถูกแล้วแต่คำสั่งที่รันมันผิด"""
    return (one.patch, one.command) == (other.patch, other.command)


def write_test(
    bench: Bench,
    lab: Lab,
    bug: str,
    model: Model,
    suite: str,
    approve: Approve,
    earlier: tuple[Proof, str, bytes] | None = None,
    new: bool = False,
) -> tuple[Proof, str] | None:
    """ให้ AI เขียนเทสต์ที่ล้มจนกว่างานจะเสร็จ คืนเทสต์กับคำสั่งรันเทสต์ทั้งหมด หรือ None ถ้าทำไม่ได้

    earlier คือเทสต์ที่เคยเขียนไว้ เหตุผลที่คนแก้บอกว่ามันผิด และงานของคนแก้ ให้ดูใหม่ว่าต้องแก้ไหม
    """
    accepted: tuple[Proof, str] | None = None
    tried: list[Proof] = []
    doubted: set[bytes] = set()
    task = bug

    with lab.box() as box:
        if earlier:
            old, reason, built = earlier
            box.apply(old.patch)
            files = ", ".join(old.files)
            request = "request" if new else "bug report"
            task = prompts.SECOND_LOOK.format(
                bug=bug, files=files, command=old.command, reason=reason, request=request
            )

        def verify(text: str) -> Check:
            nonlocal accepted
            proof = _check_proof(lab, box, text, doubted, new=new)
            if isinstance(proof, Check):
                return proof
            whole = suite or field("SUITE", text)
            whole = "" if whole.lower() == "none" else whole
            if earlier and _same(proof, earlier[0]):  # ยืนยันอันเดิม ไม่ต้องถามคนซ้ำ
                accepted = proof, whole
                return Check(True, proof.output, proof.patch)
            if earlier and len(tried) < TRIALS and not any(_same(proof, one) for one in tried):
                # เทสต์ที่ผิดที่หนึ่งมักผิดอีกที่ ถ้าไม่ลองตอนนี้ คนแก้ต้องเจอเองแล้วเถียงทีละที่
                tried.append(proof)
                trial = lab.check([proof.command], proof.patch, built)
                if not trial.ok:
                    return Check(False, prompts.STILL_FAILS.format(output=trial.output))
            bench.record("tester", "proof", show(proof) | {"suite": whole})
            wish = approve(proof)
            bench.record("tester", "answer", {"wish": wish or "", "asked": wish is not None})
            if wish:
                return Check(False, f"The person who reported the bug wants a change: {wish}")
            accepted = proof, whole
            return Check(True, proof.output, proof.patch)

        work(bench, "tester", model, task, prompts.tester(new, lab), box, verify, bench.max_steps)
    return accepted


def _check_proof(
    lab: Lab,
    box: Sandbox,
    text: str,
    doubted: set[bytes],
    fixed: Sequence[bytes] = (),
    tag: str = "",
    new: bool = False,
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
                "test file. If there is no such file yet, write it first.",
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
            f"There is no new test file{named} yet. Nothing in a last reply is run. Write "
            "the test and run it first, see it fail, and send the last reply after.",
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
    if WRONG_COMMAND.search(verdict.output):
        return Check(False, f"That command never gets to the new test:\n{verdict.output}")
    # เทสต์ของที่ยังไม่มี พังก่อนได้เช็กเป็นเรื่องปกติ เช่น import ของที่ยังไม่ได้สร้าง
    # คนเขียนเทสต์ยืนยันได้ว่า error นี้คือบั๊กจริง เพราะมีคนดูต่อ ส่วนตัวจับผิดไม่มีใครดูต่อ
    if not new and NEVER_RAN.search(verdict.output) and (tag or patch not in doubted):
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
