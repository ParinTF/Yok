"""หัวใจของ agent: ถามโมเดล รันคำสั่ง ส่งผลกลับ แล้ววนจนผ่านการตรวจจริง

ไฟล์นี้ไม่รู้จัก Docker หรือ API เจ้าไหน รับแค่ model, run และ verify เข้ามา
คนเขียนเทสต์ คนแก้ และตัวจับผิดจึงใช้ loop เดียวกันได้ ต่างกันแค่คำสั่งที่ให้กับวิธีตรวจ
"""

from __future__ import annotations

import re
import threading
from collections.abc import Callable
from dataclasses import asdict, dataclass, field, fields
from typing import Any, Protocol


@dataclass(frozen=True)
class Manner:
    """วิธีสั่งคำสั่งที่โมเดลถนัด ข้อความพวกนี้ถูกใส่ในคำสั่งแทนชื่อช่อง"""

    how: str  # สั่งยังไง
    nothing: str  # ตอบโดยไม่สั่งอะไรคือยังไง
    unit: str  # คำสั่งหนึ่งชุดเรียกว่าอะไร
    again: str  # บอกตอนที่ตอบผิดรูปแบบ


HOW, NOTHING = "<<how>>", "<<nothing>>"  # ช่องที่รอเติมใน prompts.py

PLAIN = Manner(
    how="Exactly one fenced block that starts with ```bash and holds the commands to run. If the "
    "commands contain ``` themselves, use a longer fence such as ````bash.",
    nothing="with no bash block",
    unit="bash blocks",
    again="There are no tools to call here. Send exactly one block like the one below, or finish "
    "with a line that says only TASK_DONE.\n\n```bash\nls\n```",
)

# รั้วปิดต้องยาวเท่ารั้วเปิด โมเดลจึงใช้ ````bash ครอบคำสั่งที่มี ``` ข้างในได้
BLOCK = re.compile(r"^(`{3,})(?:bash|sh|shell)[ \t]*\n(.*?)^\1[ \t]*$", re.MULTILINE | re.DOTALL)
# บางโมเดลเขียนต่อท้ายประโยคหรือใส่ตัวหนา ถ้าอ่านผิดว่าเสร็จก็แค่เสียเวลาตรวจหนึ่งรอบ
DONE = re.compile(r"[ \t*`(]*\bTASK_DONE[ \t*`.)]*$", re.MULTILINE)
# สิ่งที่โมเดลชอบเขียนนำหน้าบรรทัดแบบ `TEST: คำสั่ง` เช่น เลขข้อ ตัวหนา หรือครอบทั้งบรรทัดด้วย `
LEAD = r"^([ \t>*`\d.)•-]*)"
# บรรทัดที่มีเฉพาะในข้อความปิดงาน โมเดลตัวเล็กบางทีเขียนครบแต่ลืมคำว่า TASK_DONE
CLOSING = re.compile(rf"{LEAD}(?:TEST|TRY|NAME)[*`]*:", re.MULTILINE)

# คำสั่งที่ไม่ทำอะไรเลย เช่น `true` หรือ `cd /work && echo ok`
IDLE = re.compile(r"(?:(?:cd [\w./-]+|true|:|echo\b[^;&|<>$`\n]*)\s*(?:;|&&|\n|\Z)\s*)+")

THOUGHTS = "reasoning_content"  # ชื่อช่องที่เซิร์ฟเวอร์ของโมเดลเปิดใช้เก็บความคิดก่อนตอบ
OLD_LENGTH = 300  # ตัวอักษรที่เหลือไว้ของข้อความเก่า ตอนที่บทสนทนายาวเกินที่โมเดลรับได้
STUCK = 5  # ตอบติดกันกี่ครั้งโดยไม่ได้รันอะไรเลย ถึงจะถือว่าวนอยู่กับที่
HURRY = 3  # เหลืออีกกี่รอบถึงจะเตือนให้สรุป ไม่งั้นบางตัวอ่านโค้ดเพลินจนหมดรอบโดยไม่ได้ตอบอะไร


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

    @property
    def low(self) -> bool:
        """ใกล้หมดจนควรสรุปได้แล้ว"""
        return self.empty


class Share(Meter):
    """ส่วนของตัวที่เขียนได้จำกัด โมเดลที่รันบน CPU เขียนช้ากว่าอ่านมาก จึงนับเฉพาะที่เขียน"""

    def __init__(self, whole: Meter, written: int = 0) -> None:
        super().__init__(whole.limit)
        self._whole = whole
        self.allow(written)

    def allow(self, written: int) -> None:
        """จากตรงนี้ไปเขียนได้อีกกี่ token 0 คือไม่จำกัด"""
        self._since, self._written = self.used.output, written

    def add(self, usage: Usage) -> None:
        super().add(usage)
        self._whole.add(usage)

    def _over(self, part: float) -> bool:
        return 0 < self._written * part <= self.used.output - self._since

    @property
    def empty(self) -> bool:
        return self._whole.empty or self._over(1)

    @property
    def low(self) -> bool:
        return self._over(0.6)


@dataclass(frozen=True)
class Reply:
    text: str
    usage: Usage = Usage()
    spoken: dict[str, Any] = field(default_factory=dict)  # คำตอบในแบบของโมเดลเอง ไว้ส่งกลับไปให้มันดู
    cut: bool = False  # ยาวจนโดนตัดก่อนจะเขียนจบ


class TooLong(RuntimeError):
    """บทสนทนายาวเกินที่โมเดลรับได้"""


class Model(Protocol):
    name: str
    manner: Manner

    def ask(self, system: str, messages: list[dict[str, Any]]) -> Reply:
        """messages มี role กับ content เสมอ ของโมเดลเองมี spoken ที่มันเคยคืนมาด้วย"""
        ...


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
    reason: str  # done, max_steps, token_budget หรือ stuck
    steps: int
    check: Check
    closing: str = ""  # ข้อความปิดงานล่าสุดของโมเดล ถึงจะไม่ผ่านการตรวจก็ตาม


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
    messages: list[dict[str, Any]] = [{"role": "user", "content": task}]
    step = idle = 0
    closing = ""

    while step < max_steps and idle < STUCK and not meter.empty:
        step += 1
        idle += 1
        while True:
            try:
                reply = model.ask(system, messages)
                break
            except TooLong:
                if not _shorten(messages):
                    raise
                on_event("shortened", {"step": step})
        meter.add(reply.usage)
        text = reply.text.replace("\r\n", "\n").strip()
        messages.append(
            {"role": "assistant", "content": text or "(empty reply)", "spoken": reply.spoken}
        )
        on_event("reply", {"step": step, "text": text, "usage": asdict(reply.usage)})

        commands = [match.group(2) for match in BLOCK.finditer(text)]
        said = BLOCK.sub("", text).strip()
        claim = said if len(commands) < 2 and _closes(said) else ""
        told: list[str] = []
        does_nothing = False
        if len(commands) == 1:
            result = run(commands[0])
            on_event("command", {"step": step, "command": commands[0], **asdict(result)})
            told.append(f"exit code: {result.exit_code}\n{result.output or '(no output)'}")
            does_nothing = IDLE.fullmatch(commands[0].strip()) is not None
            if does_nothing:
                # บางตัวคิดว่าต้องสั่งอะไรทุกครั้ง พอเสร็จจึงสั่ง `echo ok` หรือเขียนบรรทัดท้ายๆ ไว้ใน echo
                claim = f"{said}\n\n{result.output}".strip() if _closes(result.output) else said
            else:
                idle = 0
        elif not claim:
            on_event("bad_format", {"step": step, "blocks": len(commands)})
            wrong = f"had {len(commands)} {model.manner.unit}" if text else "was empty"
            if reply.cut:
                wrong = "was too long and got cut off, so do it in smaller pieces"
            told.append(f"Nothing was run: your reply {wrong}. {model.manner.again}")
        if claim:
            # โมเดลบอกว่าเสร็จไม่ได้แปลว่าเสร็จ ต้องผ่านการตรวจของเราก่อน
            closing = claim
            check = verify(claim)
            on_event("verify", _describe(step, check, claimed=True))
            if check.ok:
                return Outcome(True, "done", step, check, closing)
            told.append(f"Not done yet. {check.output}")
        if does_nothing:
            nothing = model.manner.nothing
            told.append(f"That command does nothing. The last reply has to be one {nothing}.")
        if meter.low:
            told.append("Time is nearly up. Send the last reply now, with what you have found.")
        elif 0 < (left := max_steps - step) <= HURRY:
            told.append(
                f"Replies left: {left}. Finish, and send the last reply before they run out."
            )
        messages.append({"role": "user", "content": "\n\n".join(told)})

    # หยุดก่อนที่มันจะบอกว่าเสร็จ แต่งานอาจเสร็จพอดี ตรวจให้อีกครั้งก่อนตัดสิน
    check = verify("")
    on_event("verify", _describe(step, check, claimed=False))
    reason = "token_budget" if meter.empty else "stuck" if idle == STUCK else "max_steps"
    return Outcome(check.ok, reason, step, check, closing)


def _closes(text: str) -> bool:
    return bool(DONE.search(text) or CLOSING.search(text))


def _shorten(messages: list[dict[str, Any]]) -> bool:
    """ทิ้งความคิดเก่าก่อน ถ้าไม่มีแล้วก็ตัดข้อความเก่าครึ่งหนึ่งให้เหลือแค่ต้นๆ

    เว้นโจทย์กับข้อความล่าสุด คืน False ถ้าไม่เหลือให้ตัดแล้ว
    """
    thoughts = [
        message["spoken"] for message in messages if message.get("spoken", {}).get(THOUGHTS)
    ]
    for spoken in thoughts:
        del spoken[THOUGHTS]
    if thoughts:
        return True
    long = [message for message in messages[1:-1] if len(message["content"]) > OLD_LENGTH * 2]
    for message in long[: (len(long) + 1) // 2]:
        start = message["content"][:OLD_LENGTH]
        message["content"] = (
            f"{start}\n[the rest was cut to save space, run it again if you need it]"
        )
        message["spoken"] = {}
    return bool(long)


def _describe(step: int, check: Check, claimed: bool) -> dict[str, Any]:
    return {
        "step": step,
        "claimed": claimed,  # โมเดลบอกเองว่าเสร็จ หรือเราตรวจเพราะครบเพดาน
        "ok": check.ok,
        "output": check.output,
        "ignored": list(check.ignored),
    }
