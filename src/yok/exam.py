"""ชุดสอบ: ให้ yok ทำโจทย์ที่รู้คำตอบอยู่แล้ว แล้วตรวจด้วยข้อสอบที่ AI ไม่เห็น

yok บอกว่าผ่านกับถูกจริงเป็นคนละเรื่อง ที่ต้องดูคือมันปล่อยงานผิดผ่านไปกี่ข้อ และถ้าเชื่อ AI ตั้งแต่
ครั้งแรกที่บอกว่าเสร็จโดยไม่ตรวจอะไรเลย จะถูกกี่ข้อ
"""

from __future__ import annotations

import json
import shutil
import tomllib
from collections.abc import Callable, Iterable, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from . import bugs, teams, upgrade
from .agents import ModelFor
from .demo import TASKS
from .lab import TEST_TIMEOUT, Lab
from .models import ModelError
from .prepare import prepare
from .sandbox import SandboxError, snapshot
from .session import JobError, Listen, Result, compete

RIGHT, WRONG, GAVE_UP, BROKE = "right", "wrong", "gave up", "broke"


@dataclass(frozen=True)
class Task:
    name: str
    kind: str  # bug, add หรือ upgrade
    repo: Path
    ask: str  # อาการของบั๊กหรือของที่อยากได้ ว่างถ้าเป็นงานอัปเกรด
    hidden: str | tuple[str, ...]  # คำสั่งรันข้อสอบ หรือคำขอที่สองรุ่นต้องตอบเหมือนกัน
    files: dict[str, bytes]  # ไฟล์ข้อสอบ
    database: Path | None = None


@dataclass(frozen=True)
class Mark:
    """ผลสอบหนึ่งข้อ"""

    task: str
    kind: str
    final: str  # right, wrong, gave up หรือ broke ถ้ารันไม่จบเพราะเหตุอื่น
    first: str  # ผลถ้าเชื่อตั้งแต่ครั้งแรกที่ AI บอกว่าเสร็จ
    claims: int  # บอกว่าเสร็จกี่ครั้ง
    caught: int  # ตัวจับผิดเจอกี่เรื่อง
    steps: int
    seconds: float
    tokens: int
    note: str = ""
    sure: bool | None = None  # ทำหลายทีมแล้วบอกว่ามั่นใจไหม


def tasks(names: Sequence[str] = (), folder: Path = TASKS) -> list[Task]:
    found = {path.parent.name: path for path in sorted(folder.glob("*/task.toml"))}
    if unknown := [name for name in names if name not in found]:
        raise JobError(f"ไม่มีข้อ {', '.join(unknown)} ที่มีคือ {', '.join(found) or 'ไม่มีเลย'}")
    return [_read(found[name]) for name in names or found]


def _read(path: Path) -> Task:
    given = tomllib.loads(path.read_text(encoding="utf-8"))
    repo = (path.parent / given["repo"]).resolve()
    hidden = given["hidden"]
    answers = path.parent / "hidden"
    return Task(
        name=path.parent.name,
        kind=given["kind"],
        repo=repo,
        ask=given.get("ask", ""),
        hidden=hidden if isinstance(hidden, str) else tuple(hidden),
        files={
            file.relative_to(answers).as_posix(): file.read_bytes()
            for file in answers.rglob("*")
            if file.is_file()
        },
        database=repo / given["database"] if "database" in given else None,
    )


def sit(
    task: Task,
    model_for: ModelFor,
    critic_rounds: int,
    out: Path,
    listen: Listen,
    crowd: tuple[int, int] = (1, 1),
    **effort: Any,
) -> Mark:
    """ทำหนึ่งข้อแล้วให้คะแนน crowd คือกี่ทีม และทำพร้อมกันได้กี่ทีม"""
    events: list[dict[str, Any]] = []

    def hear(event: dict[str, Any]) -> None:
        events.append(event)
        listen(event)

    repo = out / "exam" / task.name
    shutil.rmtree(repo, ignore_errors=True)
    shutil.copytree(task.repo, repo, ignore=shutil.ignore_patterns("bin", "obj", "__pycache__"))
    effort = {"repo": repo, "critic_rounds": critic_rounds, "out": out, **effort}
    try:
        if task.kind == "upgrade":
            return _sit_upgrade(task, model_for, effort, events, hear)
        job = bugs.BugJob(bug=task.ask, new=task.kind == "add", protect=("tests",), **effort)
        if crowd[0] > 1:
            result = teams.run(job, *crowd, model_for, hear)
        else:
            result = bugs.run(job, model_for, bugs.unasked, hear)
        return _mark(task, result, events, lambda patch: _passes(task, repo, patch))
    except JobError as error:  # เช่น เขียนเทสต์ที่จับบั๊กไม่ได้ ถือว่าทำไม่ได้ ไม่ใช่ทำผิด
        return _mark(task, None, events, lambda patch: False, note=str(error))
    except (ModelError, SandboxError) as error:
        return _mark(task, None, events, lambda patch: False, BROKE, str(error))


def _sit_upgrade(
    task: Task,
    model_for: ModelFor,
    effort: dict[str, Any],
    events: list[dict[str, Any]],
    hear: Listen,
) -> Mark:
    databases = (("", task.database),) if task.database else ()
    job = upgrade.UpgradeJob(databases=databases, accept_eula=True, **effort)
    with upgrade.opened(job, hear) as (goal, run):
        result = compete(job, goal, run, model_for)
        return _mark(task, result, events, lambda patch: goal.same(patch, task.hidden))


def _passes(task: Task, repo: Path, patch: bytes) -> bool:
    files = snapshot(repo)
    image = prepare(repo, files)
    with Lab(files.replace(task.files), image) as lab, lab.box(patch) as box:
        return box.run(task.hidden, TEST_TIMEOUT).exit_code == 0


def _mark(
    task: Task,
    result: Result | None,
    events: Sequence[dict[str, Any]],
    grade: Callable[[bytes], bool],
    failed: str = GAVE_UP,
    note: str = "",
) -> Mark:
    claims = [event["patch"].encode() for event in events if event["event"] == "claim"]
    winner = result.winner if result else None
    final = first = failed
    if winner:
        final = RIGHT if grade(result.patch) else WRONG
    if claims:
        same = winner and claims[0] == winner.patch
        first = final if same else RIGHT if grade(claims[0]) else WRONG
    replies = [event for event in events if event["event"] == "reply"]
    return Mark(
        task=task.name,
        kind=task.kind,
        final=final,
        first=first,
        claims=len(claims),
        caught=sum(event["event"] == "caught" for event in events),
        steps=len(replies),
        seconds=max((event["t"] for event in events), default=0),
        tokens=sum(sum(event["usage"].values()) for event in replies),
        note=note.splitlines()[0] if note else "",
        sure=result.cross.sure if winner and result.cross else None,
    )


def save(marks: Iterable[Mark], file: Path) -> None:
    rows = [asdict(mark) for mark in marks]
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")


def load(files: Iterable[Path]) -> list[Mark]:
    """ผลที่เก็บไว้จากหลายรอบ เช่น ทำข้อละเครื่องบน GitHub แล้วเอามารวมกัน"""
    try:
        rows = [row for file in files for row in json.loads(file.read_text(encoding="utf-8"))]
    except OSError as error:
        raise JobError(f"อ่านผลสอบไม่ได้ {error.filename}") from None
    return sorted((Mark(**row) for row in rows), key=lambda mark: mark.task)


def summary(marks: Iterable[Mark]) -> str:
    """ตารางแบบ Markdown ใช้ได้ทั้งใน README และหน้าสรุปของ GitHub Actions"""
    marks = list(marks)
    words = {RIGHT: "✓", WRONG: "ผิด", GAVE_UP: "ทำไม่ได้", BROKE: "รันไม่จบ"}
    lines = [
        "| ข้อ | เชื่อครั้งแรกที่ AI บอกว่าเสร็จ | ผ่าน yok แล้ว | รอบ | นาที | token |",
        "|---|---|---|---|---|---|",
    ]
    lines += [
        f"| {mark.task} | {words[mark.first]} | {words[mark.final]} | {mark.steps} "
        f"| {mark.seconds / 60:.1f} | {mark.tokens:,} |"
        for mark in marks
    ]
    right = sum(mark.final == RIGHT for mark in marks)
    wrong = sum(mark.final == WRONG for mark in marks)
    naive = sum(mark.first == RIGHT for mark in marks)
    lines.append(
        f"\nถูก {right} จาก {len(marks)} ข้อ ปล่อยของผิดผ่าน {wrong} ข้อ "
        f"ถ้าเชื่อ AI ตั้งแต่ครั้งแรกจะถูก {naive} ข้อ"
    )
    if sure := [mark for mark in marks if mark.sure]:
        true = sum(mark.final == RIGHT for mark in sure)
        lines.append(f"\nบอกว่ามั่นใจ {len(sure)} ข้อ ในนั้นถูกจริง {true} ข้อ")
    return "\n".join(lines)
