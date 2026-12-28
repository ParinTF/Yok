"""ส่วนที่ทุกงานใช้เหมือนกัน: จดทุกอย่างที่เกิด ปล่อยให้แข่ง เลือกผู้ชนะ เก็บผลงาน"""

from __future__ import annotations

import json
import os
import subprocess
import threading
import time
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from datetime import datetime
from functools import partial
from pathlib import Path
from typing import Any

from .agents import Bench, Dispute, Goal, ModelFor, Proof, Repair, fix
from .loop import Meter, Usage
from .report import report

TOKENS_PER_RACER = 500_000


class JobError(RuntimeError):
    """เริ่มงานหรือใช้ผลงานไม่ได้ พร้อมเหตุผลที่คนอ่านแล้วแก้ได้"""


@dataclass(frozen=True, kw_only=True)
class Job:
    """สิ่งที่ทุกงานต้องบอก งานแต่ละแบบเพิ่มของตัวเองต่อจากนี้"""

    repo: Path
    number: int = 1  # เลขของคนแก้ตัวแรก แต่ละทีมเริ่มคนละเลข จะได้แนวทางต่างกันและชื่อไม่ชนกัน
    racers: int = 1
    critic_rounds: int = 0
    review_tokens: int = 0  # ตัวจับผิดเขียนได้กี่ token ต่อรอบ 0 คือไม่จำกัด
    max_steps: int = 30
    token_budget: int = 0  # 0 คือคิดตามจำนวนตัวที่แข่ง
    note: str = ""  # ข้อความที่อยากให้ขึ้นในหน้าเว็บ
    out: Path = Path("runs")
    folder: Path | None = None  # โฟลเดอร์ของงานนี้ ไม่บอกคือสร้างใหม่ใน out


@dataclass(frozen=True)
class Cross:
    """ผลสอบไขว้ระหว่างทีม ของคำตอบที่ถูกเลือก"""

    teams: int  # มีเทสต์ของกี่ทีมมาสอบ
    tests: int
    passed: int
    against: tuple[Proof, ...] = ()  # เทสต์ที่คำตอบนี้ไม่ผ่าน ให้คนตัดสินว่าใครถูก
    void: tuple[Dispute, ...] = ()  # เทสต์ที่ไม่มีใครผ่าน และคนแก้ในทีมเดียวกันเองบอกว่ามันผิด
    doubts: tuple[str, ...] = ()  # เหตุผลอื่นที่ยังไม่มั่นใจ แม้จะผ่านเทสต์ทุกอัน

    @property
    def sure(self) -> bool:
        return self.teams > 1 and self.passed == self.tests and not (self.against or self.doubts)


@dataclass(frozen=True)
class Result:
    folder: Path
    title: str
    winner: Repair | None
    repairs: tuple[Repair, ...]
    kept: tuple[Proof, ...]  # เรื่องที่ตัวจับผิดเจอ และผู้ชนะผ่านแล้ว
    missed: dict[str, list[str]]  # เรื่องที่แต่ละตัวไม่ผ่านตอนสอบซ้ำ เพราะตัวจับผิดของตัวเองไม่เจอ
    evidence: tuple[str, ...]
    patch: bytes
    seconds: float
    usage: Usage
    cross: Cross | None = None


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
            self._write({"t": self.seconds, "actor": actor, "event": kind, **data})

    def replay(self, earlier: Sequence[dict[str, Any]]) -> None:
        """จดสิ่งที่เกิดไปแล้วที่อื่น เหตุการณ์ใหม่จะต่อจากอันสุดท้าย"""
        with self._lock:
            for event in sorted(earlier, key=lambda event: event["t"]):
                self._write(event)
            self._start -= max((event["t"] for event in earlier), default=0)

    def _write(self, event: dict[str, Any]) -> None:
        self._file.write(json.dumps(event, ensure_ascii=False) + "\n")
        self._file.flush()
        self._listen(event)

    @property
    def seconds(self) -> float:
        return round(time.monotonic() - self._start, 2)

    def close(self) -> None:
        self._file.close()


@dataclass(frozen=True)
class Run:
    """งานที่กำลังทำอยู่"""

    folder: Path
    title: str
    record: Recorder
    bench: Bench


def preparing(listen: Listen) -> Callable[[str], None]:
    """บอกคนที่รออยู่ว่ากำลังลงของ ตอนนี้ยังไม่มีโฟลเดอร์งานให้จด"""
    return lambda setup: listen({"t": 0, "actor": "job", "event": "preparing", "setup": setup})


@contextmanager
def open_run(
    job: Job, listen: Listen, kind: str, title: str, teams: Sequence[int] = ()
) -> Iterator[Run]:
    """เปิดโฟลเดอร์งานกับสมุดจด ถ้าข้างในล้มก็จดไว้ด้วยว่าล้มเพราะอะไร"""
    folder = _new_folder(job)
    record = Recorder(folder, listen)
    record(
        "job",
        "start",
        {
            "kind": kind,
            "bug": title,
            "note": job.note,
            "repo": job.repo.name,
            "racers": job.racers,
            "teams": list(teams),
            "critic": job.critic_rounds > 0,
            "started": datetime.now().astimezone().isoformat(timespec="seconds"),
        },
    )
    meter = Meter(job.token_budget or TOKENS_PER_RACER * job.racers)
    try:
        yield Run(folder, title, record, Bench(meter, record, job.max_steps, job.review_tokens))
    except BaseException as error:
        record("job", "error", {"message": str(error) or "ถูกสั่งให้หยุด"})
        raise
    finally:
        record.close()


def compete(job: Job, goal: Goal, run: Run, model_for: ModelFor) -> Result:
    """ปล่อยคนแก้ทุกตัวพร้อมกัน เลือกผู้ชนะ แล้วเก็บผลงานลงโฟลเดอร์ของงาน"""
    numbers = range(job.number, job.number + job.racers)
    entry = partial(fix, run.bench, goal, model_for=model_for, critic_rounds=job.critic_rounds)
    repairs = _race([partial(entry, number) for number in numbers])
    winner, kept, missed = _judge(goal, repairs)
    result = Result(
        folder=run.folder,
        title=run.title,
        winner=winner,
        repairs=tuple(repairs),
        kept=tuple(kept),
        missed=missed,
        evidence=tuple(goal.evidence(winner)) if winner else (),
        patch=goal.finish(winner, kept) if winner else max(repairs, key=lambda r: r.lines).patch,
        seconds=run.record.seconds,
        usage=run.bench.meter.used,
    )
    conclude(job, run, result)
    return result


def conclude(job: Job, run: Run, result: Result) -> None:
    """เก็บผลงานลงโฟลเดอร์ แล้วจดว่าจบแล้ว"""
    winner = result.winner
    _save(job, result)
    run.record(
        "job",
        "finish",
        {
            "solved": winner is not None,
            "winner": winner.actor if winner else "",
            "summary": winner.summary if winner else "",
            "kept": [case.note for case in result.kept],
            "missed": result.missed,
            "sure": result.cross.sure if result.cross else None,
            "doubts": list(result.cross.doubts) if result.cross else [],
            "patch": result.patch.decode(errors="replace"),
            "tokens": result.usage.total,
        },
    )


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
    goal: Goal, repairs: Sequence[Repair]
) -> tuple[Repair | None, list[Proof], dict[str, list[str]]]:
    """เอาเรื่องที่ตัวจับผิดทุกตัวเจอมาสอบทุกคนซ้ำ แล้วเลือกคนที่พลาดน้อยสุดและแก้น้อยสุด"""
    cases = [case for repair in repairs for case in repair.found]
    missed: dict[str, list[str]] = {}
    ranked = []
    for repair in repairs:
        if not repair.solved:
            continue
        failed: tuple[Proof, ...] = ()
        if cases or goal.handed:  # มีเรื่องที่บางตัวยังไม่เคยเจอ หรือเทสต์เปลี่ยนไปหลังจากบางตัวผ่านแล้ว
            settled = [dispute.proof for dispute in repair.disputes]
            finding = goal.check(repair.patch, cases, settled)
            failed = finding.failed
            if not finding.ok and not failed:
                continue  # ผ่านตอนแข่งแต่ตรวจซ้ำแล้วไม่ผ่าน เชื่อไม่ได้
        if failed:
            missed[repair.actor] = [case.note for case in failed]
        doubts = len(failed) + len(repair.disputes)
        kept = [case for case in cases if case not in failed]
        ranked.append(((doubts, repair.lines, repair.steps), repair, kept))
    if not ranked:
        return None, [], missed
    _, winner, kept = min(ranked, key=lambda item: item[0])
    return winner, kept, missed


def _save(job: Job, result: Result) -> None:
    winner = result.winner
    (result.folder / "patch.diff").write_bytes(result.patch)
    (result.folder / "report.md").write_text(report(job, result), encoding="utf-8")
    summary = {
        "solved": winner is not None,
        "winner": winner.actor if winner else None,
        "repo": str(job.repo),
        "title": result.title,
        "evidence": list(result.evidence),
        "sure": result.cross.sure if result.cross else None,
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
                "missed": result.missed.get(repair.actor, []),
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
    folder = job.folder or job.out / f"{stamp}-{job.repo.name}"
    folder.mkdir(parents=True)
    return folder
