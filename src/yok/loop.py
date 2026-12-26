"""หัวใจของ agent: ถามโมเดล รันคำสั่ง ส่งผลกลับ แล้ววนจนผ่านการตรวจจริง

ไฟล์นี้ไม่รู้จัก Docker หรือ API เจ้าไหน รับแค่ model, run และ verify เข้ามา
คนเขียนเทสต์ คนแก้ และตัวจับผิดจึงใช้ loop เดียวกันได้ ต่างกันแค่คำสั่งที่ให้กับวิธีตรวจ
"""

from __future__ import annotations

import re
import threading
from collections.abc import Callable
from dataclasses import asdict, dataclass, fields
from typing import Any, Protocol

# รั้วปิดต้องยาวเท่ารั้วเปิด โมเดลจึงใช้ ````bash ครอบคำสั่งที่มี ``` ข้างในได้
BLOCK = re.compile(r"^(`{3,})(?:bash|sh|shell)[ \t]*\n(.*?)^\1[ \t]*$", re.MULTILINE | re.DOTALL)
DONE = re.compile(r"^[ \t]*TASK_DONE[ \t]*$", re.MULTILINE)


@dataclass(frozen=True)
class Usage:
    input: int = 0
    cache_write: int = 0
    cache_read: int = 0
    output: int = 0

    @property
    def total(self) -> int:
        return self.input + self.cache_write + self.cache_read + self.output

    def __add__(self, other: Usage) -> Usage:
        return Usage(*(getattr(self, f.name) + getattr(other, f.name) for f in fields(self)))


class Meter:
    """นับ token รวมของทั้งงาน หลายตัวที่ทำพร้อมกันใช้มิเตอร์เดียวกัน"""

    def __init__(self, limit: int) -> None:
        self.limit = limit
        self.used = Usage()
        self._lock = threading.Lock()

    def add(self, usage: Usage) -> None:
        with self._lock:
            self.used += usage

    @property
    def empty(self) -> bool:
        return self.used.total >= self.limit


@dataclass(frozen=True)
class Reply:
    text: str
    usage: Usage = Usage()


class Model(Protocol):
    name: str

    def ask(self, system: str, messages: list[dict[str, str]]) -> Reply: ...


@dataclass(frozen=True)
class CommandResult:
    exit_code: int
    output: str
    seconds: float = 0.0


@dataclass(frozen=True)
class Check:
    """ผลตรวจงานของโมเดล ทำโดยเรา ไม่ใช่โมเดล ถ้าไม่ผ่าน output คือสิ่งที่จะบอกให้มันแก้"""

    ok: bool
    output: str
    patch: bytes = b""
    ignored: tuple[str, ...] = ()  # ไฟล์ที่โมเดลแก้แต่ถูกตัดทิ้ง เช่น ไฟล์เทสต์


@dataclass(frozen=True)
class Outcome:
    solved: bool
    reason: str  # done, max_steps หรือ token_budget
    steps: int
    check: Check
    closing: str = ""  # ข้อความปิดงานของโมเดล


def solve(
    task: str,
    model: Model,
    run: Callable[[str], CommandResult],
    verify: Callable[[str], Check],
    *,
    system: str,
    meter: Meter,
    max_steps: int = 30,
    on_event: Callable[[str, dict[str, Any]], None] = lambda kind, data: None,
) -> Outcome:
    messages = [{"role": "user", "content": task}]
    step = 0

    while step < max_steps and not meter.empty:
        step += 1
        reply = model.ask(system, messages)
        meter.add(reply.usage)
        text = reply.text.replace("\r\n", "\n").strip()
        messages.append({"role": "assistant", "content": text or "(empty reply)"})
        on_event("reply", {"step": step, "text": text, "usage": asdict(reply.usage)})

        commands = [match.group(2) for match in BLOCK.finditer(text)]
        if len(commands) == 1:
            result = run(commands[0])
            on_event("command", {"step": step, "command": commands[0], **asdict(result)})
            feedback = f"exit code: {result.exit_code}\n{result.output or '(no output)'}"
        elif not commands and DONE.search(text):
            # โมเดลบอกว่าเสร็จไม่ได้แปลว่าเสร็จ ต้องผ่านการตรวจของเราก่อน
            check = verify(text)
            on_event("verify", _describe(step, check, claimed=True))
            if check.ok:
                return Outcome(True, "done", step, check, text)
            feedback = f"Not done yet. {check.output}"
        else:
            on_event("bad_format", {"step": step, "blocks": len(commands)})
            feedback = (
                f"Nothing was run: your reply had {len(commands)} bash blocks. "
                "Send exactly one ```bash block, or finish with a line that says only TASK_DONE."
            )
        messages.append({"role": "user", "content": feedback})

    # ครบเพดานแล้วแต่งานอาจเสร็จพอดี ตรวจให้อีกครั้งก่อนตัดสิน
    check = verify("")
    on_event("verify", _describe(step, check, claimed=False))
    return Outcome(check.ok, "token_budget" if meter.empty else "max_steps", step, check)


def _describe(step: int, check: Check, claimed: bool) -> dict[str, Any]:
    return {
        "step": step,
        "claimed": claimed,  # โมเดลบอกเองว่าเสร็จ หรือเราตรวจเพราะครบเพดาน
        "ok": check.ok,
        "output": check.output,
        "ignored": list(check.ignored),
    }
