"""รับงานจาก GitHub issue แล้วส่งงานกลับเป็น PR ผ่านโปรแกรม gh ที่ล็อกอินไว้แล้ว

ข้อความใน issue มาจากใครก็ได้ จึงถือว่าเชื่อไม่ได้ มันถูกส่งให้ AI ที่อยู่ใน
คอนเทนเนอร์ซึ่งไม่มีเน็ตและไม่มีรหัสผ่านอะไร และทุกอย่างที่แก้ต้องรอคนกดรับใน PR
ส่วนข้อความที่ตอบต่อท้าย อ่านเฉพาะของคนที่มีสิทธิ์ใน repo
"""

from __future__ import annotations

import _thread
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

from .report import DONE
from .session import apply

ISSUE = re.compile(r"^(?:https://github\.com/)?([\w.-]+/[\w.-]+)(?:#|/issues/)(\d+)/?$")

# workflow รันทันทีที่ push และเห็นความลับของ repo จึงไม่ยอมให้ AI แตะ แม้มีคนตรวจ PR ทีหลัง
FORBIDDEN = ".github/"

MOST_LINES = 120  # patch ที่ยาวกว่านี้ไปอ่านในหน้าเทียบของ GitHub ดีกว่า
WAKE = signal.SIGBREAK if sys.platform == "win32" else signal.SIGUSR1


class GitHubError(RuntimeError):
    """คุยกับ GitHub ไม่สำเร็จ"""


class Enough(BaseException):
    """ทีมอื่นเสร็จมากพอแล้ว คนไม่ต้องรอทีมที่ช้าที่สุด

    ไม่ใช่ Exception เพราะเกิดตอนไหนก็ได้ และ library ที่คุยกับโมเดลจับ Exception ทุกอย่างไว้ลองใหม่เอง
    """


# ช่องในแบบฟอร์มของ issue
FOLDER = re.compile(r"^### (?:โฟลเดอร์|Folder)[ \t]*\n+(.+)\n*", re.MULTILINE)
WISH = re.compile(r"^### (?:อยากให้ทำอะไร|What to do)[ \t]*\n+(.+)\n*", re.MULTILINE)
NEW = re.compile(r"ของใหม่|something new", re.IGNORECASE)
MOVE = re.compile(r"\.NET", re.IGNORECASE)
TERMS = re.compile(r"^- \[([ xX])\] .*SQL Server.*\n?", re.MULTILINE)  # ช่องที่ติ๊กว่ายอมรับเงื่อนไข
# หน้าที่อยากให้เทียบเพิ่มตอนย้ายเว็บ เขียนบรรทัดละหน้า เช่น /api/orders/1
VISIT = re.compile(
    r"^[ \t]*(?:[-*][ \t]+)?`?((?:GET )?/\S*?|FORM /\S+ \S+?|POST /\S+(?: \{.*\})?)`?[ \t]*$",
    re.MULTILINE,
)

MINE = "<!-- yok -->"  # ปิดท้ายทุกข้อความของ yok จะได้ไม่อ่านคำตอบของตัวเองเป็นคำสั่ง
# ก่อนหน้านั้นบอกว่ารับเรื่องแล้ว ทำแล้ว หรือลองแล้วไม่สำเร็จ โดยรวมถึงข้อความเลขไหน
MARK = re.compile(rf"<!-- yok (took|did|tried) (\d+) -->\s*{MINE}\s*$")
QUIET = "@\u200b"  # เห็นเป็น @ ธรรมดา แต่ GitHub ไม่นับว่าเรียกใคร
LONGEST = 60_000  # GitHub ไม่รับข้อความที่ยาวเกิน 65,536 ตัวอักษร
# คำตอบที่มีแค่คำขอบคุณ ไม่ได้ขอให้ทำอะไรต่อ
THANKS = re.compile(
    r"^(?:(?:ขอบ(?:คุณ|ใจ)|โอเค|เยี่ยม|ดีมาก|สุดยอด|thank(?: you|s)?|ok(?:ay)?|great|nice|lgtm"
    r"|มาก|ๆ|เลย|นะ|ครับ|คับ|ค่ะ|คะ|จ้า|จ้ะ|very much|so much)[\W_]*)+$",
    re.IGNORECASE,
)
TRUSTED = {"OWNER", "MEMBER", "COLLABORATOR"}

AGREED = "ชื่อที่ทุกทีมใช้เหมือนกัน"

FOLLOW_UP = """\
{first}

That was done earlier, and the code in this repository already has it. Now they write:

{last}"""


@dataclass(frozen=True)
class Issue:
    repo: str
    number: int
    title: str
    body: str
    replies: tuple[str, ...] = ()  # สิ่งที่คนมีสิทธิ์ตอบต่อท้าย เก่าสุดก่อน ไม่รวมคำขอบคุณ
    branch: str = ""  # branch ที่ yok เคยทำไว้ให้ issue นี้ และยังไม่ได้รวมเข้าไป
    labels: tuple[str, ...] = ()
    # เรื่องที่ขอมีได้หลายเรื่อง คือสิ่งที่เปิด issue มา ตามด้วยคำตอบทีละข้อความ
    done: int = 0  # โค้ดมีแล้วกี่เรื่อง
    tried: int = 0  # เคยลองทำไปแล้วกี่เรื่อง รวมที่ทำไม่สำเร็จ
    until: int = 0  # เลขของข้อความล่าสุดที่รวมอยู่ในรอบนี้

    @property
    def text(self) -> str:
        """สิ่งที่ต้องทำรอบนี้ ไม่รวมส่วนที่เขียนไว้บอกโปรแกรม"""
        asked = self._asked()
        last = "\n\n".join(asked[self.done :])
        if not self.done:
            return last
        return FOLLOW_UP.format(first="\n\n".join(asked[: self.done]), last=last)

    @property
    def idle(self) -> bool:
        """ไม่มีเรื่องใหม่ คนแค่ขอบคุณ หรือรอบก่อนทำข้อความนี้ไปด้วยแล้ว ไม่ต้องเปิดเครื่องมาทำอะไร"""
        return self.tried > len(self.replies)

    @property
    def fix_title(self) -> str:
        told = self._asked()[self.done] or self.title
        what = "ย้ายรุ่น" if self.move else "เพิ่ม" if self.new else "แก้"
        return f"{what} #{self.number}: {told.splitlines()[0]}"[:100]

    def _asked(self) -> list[str]:
        title = re.sub(r"^yok:\s*", "", self.title, flags=re.IGNORECASE)
        body = TERMS.sub("", WISH.sub("", FOLDER.sub("", self.body)))
        first = f"{title}\n\n{re.sub(r'^### .*$', '', body, flags=re.MULTILINE).strip()}".strip()
        return [first, *self.replies]

    @property
    def new(self) -> bool:
        """ขอของใหม่ ไม่ได้แจ้งว่ามีอะไรพัง ดูจากแบบฟอร์ม หรือป้ายที่ GitHub มีให้ทุก repo"""
        found = WISH.search(self.body)
        return bool(NEW.search(found[1])) if found else "enhancement" in self.labels

    @property
    def move(self) -> bool:
        """ขอให้ย้ายเว็บ .NET ไปรุ่นใหม่ พอย้ายแล้ว ที่ตอบต่อมาคือเรื่องอื่นที่อยากให้แก้"""
        found = WISH.search(self.body)
        return bool(found and MOVE.search(found[1])) and not self.done

    @property
    def visits(self) -> tuple[str, ...]:
        """หน้าที่บอกมาว่าอยากให้เทียบด้วย"""
        return tuple(VISIT.findall(self.text))

    @property
    def terms(self) -> bool:
        """ยอมรับเงื่อนไขของ SQL Server แล้ว"""
        return any(mark != " " for mark in TERMS.findall(self.body))

    def place(self, checkout: Path) -> Path:
        """โฟลเดอร์ที่ issue นี้พูดถึง"""
        found = FOLDER.search(self.body)
        folder = (checkout / (found[1].strip().strip("/`") if found else "")).resolve()
        if not folder.is_dir() or not folder.is_relative_to(checkout.resolve()):
            raise GitHubError(f"ไม่พบโฟลเดอร์ {found[1].strip()} ใน {self.repo}")
        return folder


class Seen:
    """จำ issue ที่ทำไปแล้ว เปิดโปรแกรมใหม่จะได้ไม่ทำซ้ำ"""

    def __init__(self, path: Path) -> None:
        self._path = path
        self._keys = json.loads(path.read_text(encoding="utf-8")) if path.exists() else []

    def __contains__(self, key: str) -> bool:
        return key in self._keys

    def add(self, key: str) -> None:
        self._keys.append(key)
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._path.write_text(json.dumps(self._keys, indent=2), encoding="utf-8")


def parse(text: str) -> tuple[str, int]:
    found = ISSUE.match(text.strip())
    if not found:
        raise GitHubError("บอก issue แบบ owner/repo#12 หรือวางลิงก์ของ issue")
    return found.group(1), int(found.group(2))


def read(repo: str, number: int, board: str | None = None) -> Issue:
    """อ่าน issue กับคำตอบทั้งหมด แล้วดูว่าเรื่องไหนทำไปแล้ว

    board คือเลขของข้อความที่รับเรื่องรอบนี้ไว้ ทุกเครื่องที่ช่วยกันจะได้ทำเรื่องเดียวกัน
    ใครตอบเพิ่มหลังจากนั้นเป็นเรื่องของรอบหน้า
    """
    fields = "title,body,comments,labels"
    data = json.loads(_gh("issue", "view", str(number), "--repo", repo, "--json", fields))
    comments = {int(one["url"].rpartition("-")[2]): one for one in data.get("comments", [])}
    trusted = {place for place, one in comments.items() if one["authorAssociation"] in TRUSTED}
    marks = {  # คนอื่นปลอมว่าทำแล้วไม่ได้
        place: (found[1], int(found[2]))
        for place, one in comments.items()
        if (place in trusted or one["viewerDidAuthor"]) and (found := MARK.search(one["body"]))
    }
    took = marks.get(int(board or 0))
    until = took[1] if took else max(comments, default=0)
    replies = {
        place: text
        for place, one in comments.items()
        if place in trusted and place <= until and not one["body"].rstrip().endswith(MINE)
        if (text := _plain(one["body"])) and not THANKS.match(text)
    }

    def covered(*kinds: str) -> int:
        """กี่เรื่องที่ข้อความแบบนี้ของ yok รวมไว้แล้ว เรื่องแรกคือสิ่งที่เปิด issue มา"""
        last = max((to for what, to in marks.values() if what in kinds), default=-1)
        return sum(place <= last for place in [0, *replies])

    done, tried = covered("did"), covered("did", "tried")
    if os.environ.get("GITHUB_EVENT_NAME") != "issue_comment":
        tried = 0  # สั่งด้วยป้ายหรือสั่งเอง ไม่ใช่เพราะมีคนตอบ จึงต้องทำเสมอ
    again = done > len(replies)  # ทำครบแล้วแต่สั่งอีก แปลว่าให้ลองใหม่ตั้งแต่ต้น
    branch = _earlier(repo, number) if replies and not again else ""
    if again:
        done = 0
    elif branch and not marks:
        done = len(replies)  # รอบก่อนไม่ได้ตอบไว้ใน issue เดาว่าเหลือแค่เรื่องล่าสุด
    labels = tuple(label["name"] for label in data.get("labels", []))
    said = data["title"], _plain(data["body"]), tuple(replies.values())
    return Issue(repo, number, *said, branch, labels, done, tried, until)


def _plain(text: str) -> str:
    """สิ่งที่คนอ่านเห็นบนหน้าเว็บของ GitHub ไม่รวมส่วนที่ซ่อนไว้ และขึ้นบรรทัดใหม่แบบเดียวเสมอ"""
    return re.sub(r"<!--.*?-->", "", text.replace("\r\n", "\n"), flags=re.DOTALL).strip()


def _earlier(repo: str, number: int) -> str:
    """branch ล่าสุดที่ yok ทำไว้ให้ issue นี้ ถ้ารวมเข้าไปแล้วก็เริ่มจากของปัจจุบันได้เลย"""
    refs = json.loads(_gh("api", f"repos/{repo}/git/matching-refs/heads/yok/issue-{number}-"))
    names = sorted(ref["ref"].removeprefix("refs/heads/") for ref in refs)
    if not names:
        return ""
    merged = ["--head", names[-1], "--state", "merged", "--json", "number"]
    return "" if json.loads(_gh("pr", "list", "--repo", repo, *merged)) else names[-1]


def comment(issue: Issue, text: str, mark: str = "") -> str:
    """ตอบใน issue ให้คนที่รออยู่เห็น คืนเลขของข้อความ ส่วน mark คือคำใน MARK"""
    parts = [_quiet(text)[:LONGEST]]
    if run := os.environ.get("GITHUB_RUN_ID"):  # กำลังรันบน GitHub Actions
        parts.append(f"[ดูทุกขั้นที่ทำ](https://github.com/{issue.repo}/actions/runs/{run})")
    if mark:
        parts.append(f"<!-- yok {mark} {issue.until} -->")
    body = "\n\n".join([*parts, MINE])
    link = _gh("issue", "comment", str(issue.number), "--repo", issue.repo, "--body", body)
    return link.rpartition("-")[2]


def open_board(
    issue: Issue, count: int, plan: str = "", names: Sequence[str] = (), wait: str = ""
) -> str:
    """ข้อความเดียวที่ทุกทีมใช้บอกว่าถึงไหนแล้ว และใช้ดูชื่อที่ตกลงกัน คืนเลขของข้อความ"""
    after = (
        "ทีมไหนย้ายเสร็จและทุกหน้ายังตอบเหมือนเดิมก่อน จะเอาของทีมนั้น"
        if issue.move
        else "แล้วจะเอาเทสต์ของทุกทีมมาสอบไขว้"
    )
    lead = f"รับเรื่องแล้ว ให้ {count} ทีมทำแยกกันโดยไม่เห็นกัน {after} {wait}".strip()
    rows = "\n".join(f"| {number} | กำลังเปิดเครื่อง |" for number in range(1, count + 1))
    parts = [lead, f"| ทีม | ตอนนี้ |\n|---|---|\n{rows}"]
    if plan:
        parts.append(f"สิ่งที่จะได้\n\n{plan}")
    if names:
        listed = "\n".join(f"- `{name}`" for name in names)
        parts.append(f"{AGREED}\n\n{listed}")
    parts.append("อยากเปลี่ยนหรือเพิ่มอะไร ตอบในนี้ได้เลย จะทำต่อให้หลังรอบนี้เสร็จ")
    return comment(issue, "\n\n".join(parts), "took")


def agreed(issue: Issue, board: str) -> list[str]:
    """ชื่อที่ตกลงกันไว้ในข้อความบอกความคืบหน้า"""
    body = _gh("api", f"repos/{issue.repo}/issues/comments/{board}", "--jq", ".body")
    body = body.replace(QUIET, "@")
    return re.findall(r"^- `(.+)`$", body.partition(AGREED)[2], re.MULTILINE)


class Board:
    """บอกความคืบหน้าของทีมหนึ่งในข้อความที่ทุกทีมใช้ร่วมกัน และหยุดเมื่อมีคำตอบพอแล้ว"""

    # วินาที GitHub จำกัดจำนวนครั้งที่เรียกได้ต่อชั่วโมง
    EVERY = 180  # บอกความคืบหน้า
    LOOK = 60  # ดูว่าทีมอื่นเสร็จหรือยัง

    FINISHED = "เสร็จแล้ว"
    # คนมองไม่เห็น แต่ทีมอื่นอ่านออกว่าทีมนี้มีคำตอบแล้ว เหลือแค่ตัวจับผิด
    ANSWERED = "<!-- answered -->"
    WORDS = {
        "look_back": "กำลังดูอีกรอบว่ายังขาดอะไร",
        "proof": "เขียนเทสต์แล้ว",
        "claim": "กำลังตรวจในสำเนาสะอาด",
        "passed": "แก้ผ่านแล้ว ตัวจับผิดกำลังหาที่ผิด",
        "caught": "โดนจับผิด กำลังแก้ใหม่",
        "appeal": "คนแก้เถียงว่าเทสต์ผิด",
        "cleared": "ตัวจับผิดหาที่ผิดไม่เจอ",
        "visiting": "กำลังเปิดเว็บเดิมดูทุกหน้า",
        "pages": "จดคำตอบของเว็บเดิมแล้ว",
    }

    def __init__(
        self, repo: str, number: str, team: int, enough: int = 0, checked: int = 1
    ) -> None:
        self._place = f"repos/{repo}/issues/comments/{number}"
        self._team = team
        self._enough = enough  # มีคำตอบแล้วกี่ทีมถึงจะไม่ต้องรอทีมนี้ 0 คือรอเสมอ
        self._checked = checked  # และทีมอื่นตรวจเสร็จแล้วกี่ทีม
        self._answered = False
        self._over = False
        self._words = ""
        self._steps = 0
        self._told: tuple[str, float] = ("", 0)

    def __call__(self, event: dict[str, Any]) -> None:
        """รับทุกเหตุการณ์ของทีม แล้วเลือกบอกเฉพาะที่คนรออยากรู้"""
        kind, actor = event["event"], event["actor"]
        self._steps += kind == "reply"
        if kind == "begin" and actor == "tester":
            self._words = "กำลังอ่านโค้ดและเขียนเทสต์"
        elif kind == "begin" and actor.startswith("fixer"):
            self._words = "กำลังแก้"
        elif kind == "finish":
            self._words = self.FINISHED if event["solved"] else "ยังแก้ไม่ได้"
        elif kind == "error":
            self._words = "ใช้เท่าที่ทำไว้" if self._over else "หยุดกลางทาง"
        else:
            self._words = self.WORDS.get(kind, self._words)
        self._answered = self._answered or kind == "passed"
        minutes = round(event["t"] / 60)
        words = f"{self._words} ขั้นที่ {self._steps} ผ่านไป {minutes} นาที"
        words += f" {self.ANSWERED}" if self._answered else ""
        changed = self._words != self._told[0]
        if changed or (kind == "reply" and time.monotonic() - self._told[1] > self.EVERY):
            self._told = self._words, time.monotonic()
            self.tell(words, certain=kind in ("finish", "error"))
        self._over = self._over or kind in ("finish", "error")

    @contextmanager
    def waiting(self) -> Iterator[None]:
        """หยุดงานข้างในด้วย Enough เมื่อมีคำตอบพอแล้ว ต้องเรียกจาก thread หลัก

        ดูจากอีก thread เพราะโมเดลบน CPU ตอบครั้งหนึ่งได้นานหลายนาที ระหว่างนั้นไม่มีเหตุการณ์อะไรเลย
        """
        left = threading.Event()

        def stop(*_: object) -> None:
            raise Enough("มีคำตอบพอแล้ว ไม่ต้องรอทีมนี้")

        def look() -> None:
            while not left.wait(self.LOOK):
                try:
                    answered, checked = self._others(self._read())
                except GitHubError:
                    continue
                enough = answered + self._answered >= self._enough and checked >= self._checked
                if enough and not self._over:
                    self._over = True
                    _wake()
                    return

        if not self._enough:
            yield
            return
        signal.signal(WAKE, stop)
        threading.Thread(target=look, daemon=True).start()
        try:
            yield
        finally:
            left.set()
            signal.signal(WAKE, signal.SIG_IGN)  # สัญญาณที่มาช้าไปต้องไม่ปิดทั้งโปรแกรม

    def _read(self) -> str:
        return _gh("api", self._place, "--jq", ".body")

    def _others(self, body: str) -> tuple[int, int]:
        """ทีมอื่นมีคำตอบแล้วกี่ทีม และในนั้นตรวจเสร็จแล้วกี่ทีม"""
        rows = re.findall(r"^\| (\d+) \| (.*) \|$", body, re.MULTILINE)
        others = [words for team, words in rows if team != str(self._team)]
        done = [words for words in others if words.startswith(self.FINISHED)]
        return sum(words in done or self.ANSWERED in words for words in others), len(done)

    def tell(self, words: str, certain: bool = False) -> None:
        """ทุกทีมแก้ข้อความเดียวกัน จึงทับกันได้ถ้าแก้พร้อมกัน เรื่องสำคัญต้องอ่านซ้ำว่ายังอยู่"""
        row = f"| {self._team} | {words} |"
        try:
            for _ in range(3 if certain else 1):
                body = self._read()
                if row in body:
                    return
                body = re.sub(rf"^\| {self._team} \|.*$", row, body, flags=re.MULTILINE)
                _gh("api", "--method", "PATCH", self._place, "--raw-field", f"body={body}")
        except GitHubError:
            pass  # คนรออาจเห็นช้าไปบ้าง แต่งานต้องไม่หยุดเพราะเรื่องนี้


def _wake() -> None:
    """ส่งสัญญาณให้ thread หลัก ซึ่งอาจค้างรอคำตอบของโมเดลอยู่"""
    if sys.platform == "win32":
        _thread.interrupt_main(WAKE)
    else:
        signal.pthread_kill(threading.main_thread().ident, WAKE)


def story(result: Path) -> str:
    """สิ่งที่แก้กับหลักฐาน อ่านจบได้ในมือถือโดยไม่ต้องเปิดหน้าอื่น"""
    report = (result / "report.md").read_text(encoding="utf-8")
    patch = (result / "patch.diff").read_text(encoding="utf-8", errors="replace")
    text = report[report.index(f"## {DONE}") :]
    if patch.count("\n") <= MOST_LINES:
        text += f"\n````diff\n{patch.strip()}\n````"
    return text


def waiting(repo: str, label: str) -> list[int]:
    """เลขของ issue ที่ยังเปิดอยู่และติดป้ายนี้ เก่าสุดก่อน"""
    options = ["--label", label, "--state", "open", "--limit", "50", "--json", "number"]
    return sorted(
        item["number"] for item in json.loads(_gh("issue", "list", "--repo", repo, *options))
    )


@contextmanager
def checkout(issue: Issue) -> Iterator[Path]:
    """โหลด repo มาไว้ในโฟลเดอร์ชั่วคราว แล้วลบทิ้งเมื่อเสร็จ"""
    with tempfile.TemporaryDirectory(prefix="yok-", ignore_cleanup_errors=True) as place:
        folder = Path(place).resolve() / issue.repo.split("/")[1]
        options = ["--depth", "1", "--config", "core.autocrlf=false"]
        options += ["--branch", issue.branch] if issue.branch else []
        _gh("repo", "clone", issue.repo, str(folder), "--", *options)
        yield folder


def open_pull_request(folder: Path, issue: Issue, result: Path) -> str:
    """ใส่ patch ลงใน branch แล้ว push และเปิด PR พร้อมรายงานหลักฐาน คืนลิงก์ของ PR

    ใน GitHub Actions เจ้าของ repo ต้องเปิดสิทธิ์ให้ workflow สร้าง PR ก่อน ถ้ายังไม่เปิดจะคืนลิงก์ที่กด
    สร้าง PR เองได้แทน
    """
    branch = issue.branch
    if not branch:
        branch = f"yok/issue-{issue.number}-{datetime.now():%m%d%H%M%S}"
        _git(folder, "switch", "--create", branch)
    apply(result, issue.place(folder))
    _git(folder, "add", "--all")
    names = _git(folder, "diff", "--cached", "--name-only", "-z").split("\0")
    if any(name.startswith(FORBIDDEN) for name in names):
        raise GitHubError(f"AI แก้ไฟล์ใน {FORBIDDEN} ซึ่งไม่อนุญาต เลยไม่เปิด PR ดูที่แก้ได้ใน {result}")

    who = ["-c", "user.name=yok (AI)", "-c", "user.email=yok@localhost"]
    _git(folder, *who, "commit", "--quiet", "--message", issue.fix_title)
    login = "credential.https://github.com.helper"
    helper = ["-c", f"{login}=", "-c", f"{login}=!gh auth git-credential"]
    _git(folder, *helper, "push", "--quiet", "--set-upstream", "origin", branch)

    if issue.branch:  # PR ที่เปิดไว้แล้วได้ของใหม่ไปเองตอน push
        opened = ["--head", branch, "--state", "open", "--json", "url"]
        if found := json.loads(_gh("pr", "list", "--repo", issue.repo, *opened)):
            return found[0]["url"]
    main = ["--json", "defaultBranchRef", "--jq", ".defaultBranchRef.name"]
    base = _gh("repo", "view", issue.repo, *main)
    body = result / "pull-request.md"
    report = (result / "report.md").read_text(encoding="utf-8")
    note = "PR นี้เขียนโดย AI ผ่านเทสต์แล้ว แต่ยังต้องมีคนอ่านก่อนกดรับ"
    text = _quiet(f"{note}\n\nFixes #{issue.number}\n\n{report}")
    body.write_text(text[:LONGEST], encoding="utf-8")
    where = ["--repo", issue.repo, "--base", base, "--head", branch]
    title = ["--title", _quiet(issue.fix_title)]
    try:
        return _gh("pr", "create", *where, *title, "--body-file", str(body))
    except GitHubError as error:
        if "not permitted to create" not in str(error):
            raise
        filled = {"title": issue.fix_title, "body": f"Fixes #{issue.number}"}
        options = urlencode({"quick_pull": 1, **filled})
        return f"https://github.com/{issue.repo}/compare/{base}...{branch}?{options}"


def _quiet(text: str) -> str:
    """กัน @ชื่อ ในข้อความของ AI ไม่ให้ GitHub ส่งแจ้งเตือนไปหาคนที่ไม่เกี่ยว"""
    return re.sub(r"@(?=\w)", QUIET, text)


def _gh(*args: str) -> str:
    return _call("gh", *args)


def _git(folder: Path, *args: str) -> str:
    return _call("git", "-C", str(folder), *args)


def _call(*command: str) -> str:
    try:
        done = subprocess.run(command, capture_output=True, encoding="utf-8", errors="replace")
    except FileNotFoundError:
        raise GitHubError(
            f"ไม่พบคำสั่ง {command[0]} ติดตั้งจาก https://cli.github.com แล้วสั่ง gh auth login"
            if command[0] == "gh"
            else "ไม่พบคำสั่ง git"
        ) from None
    if done.returncode:
        raise GitHubError(done.stderr.strip() or f"{command[0]} จบด้วยรหัส {done.returncode}")
    return done.stdout.strip()
