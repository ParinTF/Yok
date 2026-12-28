"""SQL Server ที่เปิดไว้ให้เว็บทั้งสองรุ่น ไม่ต่อเน็ต คอนเทนเนอร์อื่นคุยกับมันได้ทางท่อเท่านั้น"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from uuid import uuid4

from .pages.databases import FILES
from .pages.sql import quote, text
from .sandbox import Pipe, SandboxError, docker, fetch_image, open_pipe, remove_all

IMAGE = "mcr.microsoft.com/mssql/server:2022-latest"
TERMS = "https://go.microsoft.com/fwlink/?LinkId=746388"
PORT = 1433
START_LIMIT = 120
MEMORY = 1536  # MB ปกติมันจะจองเกือบทั้งเครื่อง

# script ที่ SSMS สร้างให้พูดถึงเครื่องเดิมด้วย เช่น ที่อยู่ไฟล์แบบ Windows กับสิทธิ์ของแต่ละคน
# เราสร้างฐานข้อมูลเองและต่อเข้าไปด้วยสิทธิ์สูงสุด จึงเอาแค่ตารางกับข้อมูล
MACHINE = re.compile(
    r"\s*(?:/\*.*?\*/\s*)*(?:"
    r"(?:CREATE|ALTER|DROP)\s+(?:DATABASE|LOGIN|USER|ROLE|AUTHORIZATION)\b|(?:GRANT|DENY|REVOKE)\b"
    r"|EXEC(?:UTE)?\s+\S*(?:sp_addrolemember|sp_db_vardecimal_storage_format)\b)",
    re.I | re.S,
)
USE = re.compile(r"^[ \t]*USE[ \t]+(?:\[[^\]]+\]|\w+)[ \t]*;?[ \t]*\r?$", re.I | re.M)
GO = re.compile(r"^[ \t]*GO[ \t]*;?[ \t]*\r?$", re.I | re.M)


class SqlServer:
    """ใช้กับ with ออกจากบล็อกแล้วข้อมูลหายหมด"""

    def __init__(self, image: str, zone: str = "Etc/UTC") -> None:
        self._image = image  # image ของเราเอง ใช้ถือปลายท่อ
        self._zone = zone  # เขตเวลา ให้ตรงกับเว็บ
        self._label = f"yok={uuid4().hex}"
        self._password = f"Yok-{uuid4().hex}"
        self._seeds: list[str] = []
        self.pipe = Pipe("", "/run/yok-sql", PORT)

    @property
    def settings(self) -> dict[str, Any]:
        """สิ่งที่คำสั่ง pages ในคอนเทนเนอร์ของเว็บต้องรู้"""
        return {"port": PORT, "password": self._password, "seeds": self._seeds}

    def __enter__(self) -> SqlServer:
        fetch_image(IMAGE)
        given = {
            "ACCEPT_EULA": "Y",
            "MSSQL_PID": "Developer",
            "MSSQL_SA_PASSWORD": self._password,
            "MSSQL_MEMORY_LIMIT_MB": str(MEMORY),
            "TZ": self._zone,
        }
        env = [word for name, value in given.items() for word in ("--env", f"{name}={value}")]
        run = ["run", "--detach", "--rm", "--network", "none", "--label", self._label]
        try:
            self._id = docker(*run, *env, IMAGE)
            side = f"container:{self._id}"
            self.pipe = open_pipe(self._image, self._label, side, self.pipe, "sql")
        except BaseException:
            remove_all(self._label)
            raise
        return self

    def __exit__(self, *_: object) -> None:
        remove_all(self._label)

    def wait(self) -> None:
        """รอจนใช้ได้ แยกออกมาจากการเปิด จะได้เปิดหลายตัวพร้อมกัน"""
        until = time.monotonic() + START_LIMIT
        while True:
            try:
                self._sqlcmd("-Q", "SELECT 1")
                return
            except SandboxError as error:
                if time.monotonic() > until:
                    raise SandboxError(f"SQL Server เปิดไม่ขึ้น\n{error}") from None
                time.sleep(0.5)

    def _sqlcmd(self, *options: str) -> str:
        command = [
            "/opt/mssql-tools18/bin/sqlcmd",
            "-C",
            "-b",
            "-r1",
            "-I",
            "-S",
            "127.0.0.1",
            "-U",
            "sa",
        ]
        password = f"SQLCMDPASSWORD={self._password}"
        return docker("exec", "--env", password, self._id, *command, *options)

    def load(self, name: str, file: Path) -> None:
        """เตรียมข้อมูลเริ่มต้น แล้วเก็บเป็น backup ไว้ให้เปิดใหม่ได้เร็วทุกรอบ"""
        if file.suffix.lower() == ".bak":
            self._restore(name, file)
        else:
            self._create(name, read_script(file))
        kept = f"{FILES}/{name}.yok.bak"
        self._sqlcmd(
            "-Q", f"BACKUP DATABASE {quote(name)} TO DISK = {text(kept)} WITH INIT, COPY_ONLY"
        )
        self._seeds.append(name)

    def _copy(self, file: Path, inside: str) -> None:
        docker("cp", str(file), f"{self._id}:{inside}")
        docker("exec", "--user", "root", self._id, "chmod", "644", inside)

    def _restore(self, name: str, file: Path) -> None:
        inside = f"{FILES}/given.bak"
        self._copy(file, inside)
        listed = self._sqlcmd(
            "-h", "-1", "-W", "-s", "|", "-Q",
            f"SET NOCOUNT ON; RESTORE FILELISTONLY FROM DISK = {text(inside)}",
        )  # fmt: skip
        moves = ", ".join(
            f"MOVE {text(line.split('|')[0])} TO {text(f'{FILES}/{name}_{place}')}"
            for place, line in enumerate(listed.splitlines())
            if line.count("|") > 3
        )
        self._sqlcmd(
            "-Q", f"RESTORE DATABASE {quote(name)} FROM DISK = {text(inside)} WITH {moves}"
        )

    def _create(self, name: str, script: Script) -> None:
        collate = f" COLLATE {script.collation}" if script.collation else ""
        self._sqlcmd("-Q", f"CREATE DATABASE {quote(name)}{collate}")
        if script.level:
            change = f"SET COMPATIBILITY_LEVEL = {script.level}"
            self._sqlcmd("-Q", f"ALTER DATABASE {quote(name)} {change}")
        inside = "/tmp/given.sql"
        write = ["exec", "-i", self._id, "bash", "-c", f"cat > {inside}"]
        docker(*write, stdin=script.body.encode())
        self._sqlcmd("-d", name, "-f", "65001", "-i", inside)


@dataclass(frozen=True)
class Script:
    """script ที่สร้างตารางกับข้อมูล แยกส่วนที่พูดถึงตัวฐานข้อมูลเองออกมาแล้ว"""

    body: str
    collation: str  # วิธีเรียงตัวอักษร ของไทยมักเป็น Thai_CI_AS
    level: str  # รุ่นของ SQL Server ที่ฐานข้อมูลนี้ทำตัวเหมือน EF Core รุ่นใหม่ใช้คำสั่งที่รุ่นเก่าไม่มี


def read_script(file: Path) -> Script:
    text_ = _decode(file.read_bytes())
    collation = re.search(r"CREATE\s+DATABASE\b.*?\bCOLLATE\s+(\w+)", text_, re.I | re.S)
    level = re.search(r"COMPATIBILITY_LEVEL\s*=\s*(\d+)", text_, re.I)
    batches = [USE.sub("", batch) for batch in GO.split(text_) if not MACHINE.match(batch)]
    batches = [batch for batch in batches if batch.strip()]
    return Script(
        body="\nGO\n".join(batches),
        collation=collation[1] if collation else "",
        level=level[1] if level else "",
    )


def _decode(data: bytes) -> str:
    """SSMS บันทึกเป็น UTF-16 ส่วนไฟล์เก่าของไทยมักเป็น Windows-874"""
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return data.decode("utf-16")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp874", "replace")
