"""รับงานจาก GitHub issue แล้วส่งงานกลับเป็น PR ผ่านโปรแกรม gh ที่ล็อกอินไว้แล้ว

ข้อความใน issue มาจากใครก็ได้ จึงถือว่าเชื่อไม่ได้ มันถูกส่งให้ AI ที่อยู่ใน
คอนเทนเนอร์ซึ่งไม่มีเน็ตและไม่มีรหัสผ่านอะไร และทุกอย่างที่แก้ต้องรอคนกดรับใน PR
"""

from __future__ import annotations

import json
import re
import subprocess
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from .session import apply

ISSUE = re.compile(r"^(?:https://github\.com/)?([\w.-]+/[\w.-]+)(?:#|/issues/)(\d+)/?$")

# workflow รันทันทีที่ push และเห็นความลับของ repo จึงไม่ยอมให้ AI แตะ แม้มีคนตรวจ PR ทีหลัง
FORBIDDEN = ".github/"


class GitHubError(RuntimeError):
    """คุยกับ GitHub ไม่สำเร็จ"""


@dataclass(frozen=True)
class Issue:
    repo: str
    number: int
    title: str
    body: str

    @property
    def text(self) -> str:
        return f"{self.title}\n\n{self.body}".strip()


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


def read(repo: str, number: int) -> Issue:
    data = json.loads(_gh("issue", "view", str(number), "--repo", repo, "--json", "title,body"))
    return Issue(repo, number, data["title"], data["body"])


def waiting(repo: str, label: str) -> list[int]:
    """เลขของ issue ที่ยังเปิดอยู่และติดป้ายนี้ เก่าสุดก่อน"""
    options = ["--label", label, "--state", "open", "--limit", "50", "--json", "number"]
    return sorted(
        item["number"] for item in json.loads(_gh("issue", "list", "--repo", repo, *options))
    )


@contextmanager
def checkout(repo: str) -> Iterator[Path]:
    """โหลด repo มาไว้ในโฟลเดอร์ชั่วคราว แล้วลบทิ้งเมื่อเสร็จ"""
    with tempfile.TemporaryDirectory(prefix="yok-", ignore_cleanup_errors=True) as place:
        folder = Path(place).resolve() / repo.split("/")[1]
        shallow = ["--depth", "1", "--config", "core.autocrlf=false"]
        _gh("repo", "clone", repo, str(folder), "--", *shallow)
        yield folder


def open_pull_request(folder: Path, issue: Issue, result: Path) -> str:
    """ใส่ patch ลงใน branch ใหม่ push แล้วเปิด PR พร้อมรายงานหลักฐาน คืนลิงก์ของ PR"""
    base = _git(folder, "rev-parse", "--abbrev-ref", "HEAD")
    branch = f"yok/issue-{issue.number}-{datetime.now():%m%d%H%M%S}"
    _git(folder, "switch", "--create", branch)
    apply(result, folder)
    _git(folder, "add", "--all")
    names = _git(folder, "diff", "--cached", "--name-only", "-z").split("\0")
    if any(name.startswith(FORBIDDEN) for name in names):
        raise GitHubError(f"AI แก้ไฟล์ใน {FORBIDDEN} ซึ่งไม่อนุญาต เลยไม่เปิด PR ดูที่แก้ได้ใน {result}")

    title = f"แก้ #{issue.number}: {issue.title}"[:100]
    who = ["-c", "user.name=yok (AI)", "-c", "user.email=yok@localhost"]
    _git(folder, *who, "commit", "--quiet", "--message", title)
    login = "credential.https://github.com.helper"
    helper = ["-c", f"{login}=", "-c", f"{login}=!gh auth git-credential"]
    _git(folder, *helper, "push", "--quiet", "--set-upstream", "origin", branch)

    body = result / "pull-request.md"
    report = (result / "report.md").read_text(encoding="utf-8")
    note = "PR นี้เขียนโดย AI ผ่านเทสต์แล้ว แต่ยังต้องมีคนอ่านก่อนกดรับ"
    body.write_text(_quiet(f"{note}\n\nFixes #{issue.number}\n\n{report}"), encoding="utf-8")
    where = ["--repo", issue.repo, "--base", base, "--head", branch]
    return _gh("pr", "create", *where, "--title", _quiet(title), "--body-file", str(body))


def _quiet(text: str) -> str:
    """กัน @ชื่อ ในข้อความของ AI ไม่ให้ GitHub ส่งแจ้งเตือนไปหาคนที่ไม่เกี่ยว"""
    return re.sub(r"@(?=\w)", "@\u200b", text)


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
