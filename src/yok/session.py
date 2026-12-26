"""งานหนึ่งชิ้นตั้งแต่ต้นจนจบ: พิสูจน์ว่ามีบั๊ก ปล่อยให้แข่งกันแก้ เลือกผู้ชนะ เก็บหลักฐาน"""

from __future__ import annotations

import json
import os
import subprocess
import threading
import time
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from .agents import Bench, Proof, Repair, fix, write_test
from .lab import Lab, Verdict
from .loop import Meter, Model, Usage
from .prepare import prepare
from .prompts import DEFAULT_TASK
from .report import report
from .sandbox import snapshot

TOKENS_PER_RACER = 500_000


class JobError(RuntimeError):
    """เริ่มงานหรือใช้ผลงานไม่ได้ พร้อมเหตุผลที่คนอ่านแล้วแก้ได้"""


@dataclass(frozen=True)
class Job:
    repo: Path
    bug: str = ""  # เล่าอาการเป็นภาษาคน
    test: str = ""  # คำสั่งรันเทสต์ทั้งหมดของ repo
    protect: tuple[str, ...] = ()
    racers: int = 1
    critic_rounds: int = 0
    image: str | None = None
    setup: str | None = None  # คำสั่งลงของที่ repo ต้องใช้ None คือดูเอาจากไฟล์ใน repo
    network: bool = False
    max_steps: int = 30
    token_budget: int = 0  # 0 คือคิดตามจำนวนตัวที่แข่ง
    note: str = ""  # ข้อความที่อยากให้ขึ้นในหน้าเว็บ
    out: Path = Path("runs")


@dataclass(frozen=True)
class Result:
    folder: Path
    winner: Repair | None
    repairs: tuple[Repair, ...]
    proof: Proof | None
    kept: tuple[Proof, ...]  # เทสต์ของตัวจับผิดที่ผู้ชนะผ่าน และแถมไปกับ patch
    commands: tuple[str, ...]
    unusable: str  # คำสั่งรันเทสต์เดิม ถ้ามันล้มอยู่ก่อนแล้วจนใช้เทียบไม่ได้
    patch: bytes
    seconds: float
    usage: Usage


ModelFor = Callable[[str], Model]
Approve = Callable[[Proof], str]
Listen = Callable[[dict[str, Any]], None]


class Recorder:
    """เขียนทุกเหตุการณ์ลง trace.jsonl ทันทีที่เกิด หน้าเว็บจึงอ่านตามได้สดๆ"""

    def __init__(self, folder: Path, listen: Listen) -> None:
        self._file = (folder / "trace.jsonl").open("w", encoding="utf-8")
        self._listen = listen
        self._start = time.monotonic()
        self._lock = threading.Lock()

    def __call__(self, actor: str, kind: str, data: dict[str, Any]) -> None:
        with self._lock:
            event = {"t": self.seconds, "actor": actor, "event": kind, **data}
            self._file.write(json.dumps(event, ensure_ascii=False) + "\n")
            self._file.flush()
            self._listen(event)

    @property
    def seconds(self) -> float:
        return round(time.monotonic() - self._start, 2)

    def close(self) -> None:
        self._file.close()


def run(job: Job, model_for: ModelFor, approve: Approve, listen: Listen) -> Result:
    if not (job.bug or job.test):
        raise JobError("บอกอาการของบั๊ก หรือใส่ --test อย่างน้อยหนึ่งอย่าง")
    files = snapshot(job.repo, skip=job.out.resolve())
    image = prepare(job.repo, files, job.image, job.setup, lambda setup: listen(_preparing(setup)))
    lab = Lab(files, image, network=job.network)
    try:
        baseline = lab.check([job.test]) if job.test else None
        if baseline and baseline.could_not_run:
            raise JobError(f"รันคำสั่งเทสต์ไม่ได้ในคอนเทนเนอร์\n{baseline.output}")
        if baseline and baseline.ok and not job.bug:
            raise JobError("เทสต์ผ่านอยู่แล้ว บอกอาการของบั๊กมาด้วย แล้วมันจะเขียนเทสต์ให้เอง")

        folder = _new_folder(job)
        record = Recorder(folder, listen)
        try:
            return _repair(job, lab, baseline, folder, record, model_for, approve)
        except BaseException as error:
            message = str(error) or "ถูกสั่งให้หยุด"
            record("job", "error", {"message": message})
            raise
        finally:
            record.close()
    finally:
        lab.close()


def _preparing(setup: str) -> dict[str, Any]:
    return {"t": 0, "actor": "job", "event": "preparing", "setup": setup}


def _repair(
    job: Job,
    lab: Lab,
    baseline: Verdict | None,
    folder: Path,
    record: Recorder,
    model_for: ModelFor,
    approve: Approve,
) -> Result:
    meter = Meter(job.token_budget or TOKENS_PER_RACER * job.racers)
    bug = job.bug or DEFAULT_TASK
    bench = Bench(lab, meter, record, bug, job.protect, job.max_steps)
    record(
        "job",
        "start",
        {
            "bug": bug,
            "note": job.note,
            "repo": job.repo.name,
            "test": job.test,
            "racers": job.racers,
            "critic": job.critic_rounds > 0,
            "started": datetime.now().astimezone().isoformat(timespec="seconds"),
        },
    )

    proof = None
    unusable = ""
    commands = [job.test]
    failing = baseline.output if baseline else ""
    if not baseline or baseline.ok:
        written = write_test(bench, model_for("tester"), job.test, approve)
        if not written:
            raise JobError("เขียนเทสต์ที่จับบั๊กนี้ไม่ได้ ลองเล่าอาการให้ละเอียดขึ้น เช่น ใส่ตัวเลขจริง")
        proof, suite = written
        commands = [proof.command]
        failing = proof.output
        if suite:
            # เทสต์เดิมใช้ตัดสินได้ก็ต่อเมื่อมันผ่านอยู่ก่อนแล้ว
            usable = (baseline or lab.check([suite])).ok
            record("job", "suite", {"command": suite, "ok": usable})
            if usable:
                commands.append(suite)
            else:
                unusable = suite

    repairs = _race(
        [
            lambda number=number: fix(
                bench, number, model_for, commands, failing, proof, job.critic_rounds
            )
            for number in range(1, job.racers + 1)
        ]
    )
    winner, kept = _judge(lab, proof, commands, repairs)
    if winner:
        tests = [item.patch for item in (proof, *kept) if item]
        patch = lab.combine(*tests, winner.patch)
    else:
        patch = max(repairs, key=lambda repair: repair.lines).patch

    result = Result(
        folder=folder,
        winner=winner,
        repairs=tuple(repairs),
        proof=proof,
        kept=tuple(kept),
        commands=tuple(commands),
        unusable=unusable,
        patch=patch,
        seconds=record.seconds,
        usage=meter.used,
    )
    _save(job, result)
    record(
        "job",
        "finish",
        {
            "solved": winner is not None,
            "winner": winner.actor if winner else "",
            "summary": winner.summary if winner else "",
            "kept": [test.note for test in kept],
            "patch": patch.decode(errors="replace"),
            "tokens": meter.used.total,
        },
    )
    return result


def _race(entries: Sequence[Callable[[], Repair]]) -> list[Repair]:
    """ปล่อยทุกตัวพร้อมกัน ตัวไหนล้มกลางทางตัวอื่นยังวิ่งต่อ"""
    repairs: list[Repair | None] = [None] * len(entries)
    errors: list[Exception] = []

    def work(place: int, entry: Callable[[], Repair]) -> None:
        try:
            repairs[place] = entry()
        except Exception as error:
            errors.append(error)

    threads = [threading.Thread(target=work, args=item, daemon=True) for item in enumerate(entries)]
    for thread in threads:
        thread.start()
    for thread in threads:
        # รอทีละนิด ไม่งั้นบน Windows จะกด Ctrl+C ไม่ได้
        while thread.is_alive():
            thread.join(0.2)

    done = [repair for repair in repairs if repair]
    if not done:
        raise errors[0]
    return done


def _judge(
    lab: Lab, proof: Proof | None, commands: Sequence[str], repairs: Sequence[Repair]
) -> tuple[Repair | None, list[Proof]]:
    """เอาโจทย์ที่ตัวจับผิดทุกตัวเจอมาสอบทุกคนซ้ำ แล้วเลือกคนที่พลาดน้อยสุดและแก้น้อยสุด"""
    base = [proof.patch] if proof else []
    cases = [case for repair in repairs for case in repair.found]
    ranked = []
    for repair in repairs:
        if not repair.solved:
            continue
        kept: list[Proof] = []
        for case in cases:
            tests = [*kept, case]
            together = [*commands, *(test.command for test in tests)]
            patches = [*base, repair.patch, *(test.patch for test in tests)]
            if lab.check(together, *patches).ok:
                kept.append(case)
        missed = len(cases) - len(kept) + len(repair.disputes)
        ranked.append(((missed, repair.lines, repair.steps), repair, kept))
    if not ranked:
        return None, []
    _, winner, kept = min(ranked, key=lambda item: item[0])
    return winner, kept


def _save(job: Job, result: Result) -> None:
    winner = result.winner
    (result.folder / "patch.diff").write_bytes(result.patch)
    (result.folder / "report.md").write_text(report(job, result), encoding="utf-8")
    summary = {
        "solved": winner is not None,
        "winner": winner.actor if winner else None,
        "repo": str(job.repo),
        "bug": job.bug,
        "commands": list(result.commands),
        "seconds": result.seconds,
        "tokens": asdict(result.usage),
        "racers": [
            {
                "actor": repair.actor,
                "model": repair.model,
                "solved": repair.solved,
                "reason": repair.reason,
                "steps": repair.steps,
                "lines": repair.lines,
                "caught": len(repair.found) + len(repair.disputes),
                "disputes": len(repair.disputes),
                "ignored_edits": list(repair.ignored),
            }
            for repair in result.repairs
        ],
    }
    (result.folder / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def apply(folder: Path, repo: Path | None = None) -> Path:
    """เอา patch ที่ผ่านการตรวจแล้วไปใส่ใน repo จริง คืนที่อยู่ของ repo นั้น"""
    try:
        summary = json.loads((folder / "summary.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise JobError(f"ไม่พบผลงานใน {folder}") from None
    if not summary["solved"]:
        raise JobError("งานนี้ยังไม่ผ่านการตรวจ เลยไม่ใส่ให้")
    repo = (repo or Path(summary["repo"])).resolve()
    if not repo.is_dir():
        raise JobError(f"ไม่พบ repo ที่ {repo}")
    # ถ้า repo เป็นโฟลเดอร์ย่อยของ git อีกตัว git apply จะข้ามไฟล์ไปเงียบๆ จึงห้ามมองขึ้นไปข้างบน
    env = {**os.environ, "GIT_CEILING_DIRECTORIES": str(repo.parent)}
    patch = str((folder / "patch.diff").resolve())
    try:
        done = subprocess.run(
            ["git", "apply", "--whitespace=nowarn", patch], cwd=repo, env=env, capture_output=True
        )
    except FileNotFoundError:
        raise JobError("ไม่พบคำสั่ง git") from None
    if done.returncode:
        raise JobError(f"ใส่ patch ไม่ได้\n{done.stderr.decode(errors='replace').strip()}")
    return repo


def latest(out: Path, name: str = "summary.json") -> Path:
    """โฟลเดอร์งานล่าสุดที่มีไฟล์นี้"""
    runs = sorted(path.parent for path in out.glob(f"*/{name}"))
    if not runs:
        raise JobError(f"ยังไม่มีผลงานใน {out}")
    return runs[-1]


def _new_folder(job: Job) -> Path:
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")[:-3]
    folder = job.out / f"{stamp}-{job.repo.name}"
    folder.mkdir(parents=True)
    return folder
