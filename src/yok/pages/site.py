"""build เว็บใน /work แล้วเปิดขึ้นมา ทุกครั้งที่เปิดเริ่มจากไฟล์ชุดใหม่และนาฬิกาเรือนเดิม"""

from __future__ import annotations

import glob
import json
import os
import re
import shutil
import socket
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any

from .databases import Databases
from .sql import SqlError

WORK = Path("/work")
SCRATCH = Path("/tmp/yok")
START_LIMIT = 90  # วินาทีที่รอให้เว็บเปิดขึ้น


class SiteError(Exception):
    """build ไม่ผ่านหรือเปิดเว็บไม่ขึ้น"""


def build(site: dict[str, Any]) -> None:
    """ทำแบบเดียวกับตอนเอาขึ้นเครื่องจริง คือ dotnet publish"""
    folder = SCRATCH / "site"
    shutil.rmtree(folder, ignore_errors=True)
    project = site["project"]
    done = subprocess.run(
        ["dotnet", "publish", project, "-c", "Release", "-o", str(folder)],
        cwd=WORK,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        encoding="utf-8",
        errors="replace",
    )
    if done.returncode:
        lines = done.stdout.splitlines()
        errors = list(dict.fromkeys(line.strip()[:400] for line in lines if ": error " in line))
        raise SiteError(
            f"dotnet publish {project} failed:\n" + "\n".join(errors[:30] or lines[-40:])
        )
    settings = program(project).with_suffix(".runtimeconfig.json").read_text("utf-8-sig")
    framework = json.loads(settings)["runtimeOptions"].get("tfm", "")
    if framework != site["framework"]:
        raise SiteError(f"{project} was built for {framework}, not {site['framework']}")


def program(project: str) -> Path:
    """ไฟล์ .dll ที่ใช้เปิดเว็บ ปกติชื่อเดียวกับโปรเจค"""
    ending = ".runtimeconfig.json"
    names = sorted(path.name[: -len(ending)] for path in (SCRATCH / "site").glob("*" + ending))
    if not names:
        raise SiteError(f"{project} does not build a program that can run")
    wanted = Path(project).stem.lower()
    return SCRATCH / "site" / f"{next((n for n in names if n.lower() == wanted), names[0])}.dll"


class App:
    """เว็บที่เปิดอยู่หนึ่งครั้ง ใช้กับ with"""

    def __init__(self, site: dict[str, Any], clock: str) -> None:
        self.folder = Path(tempfile.mkdtemp(dir=SCRATCH))
        # เว็บอาจจดข้อมูลไว้ข้างตัวเองหรือในบ้านของผู้ใช้ เปิดรอบหน้าต้องไม่เห็นของรอบนี้
        shutil.copytree(SCRATCH / "site", self.folder / "site")
        _add_missing((WORK / site["project"]).parent, self.folder / "site")
        (self.folder / "home").mkdir()
        self.log = self.folder / "log.txt"
        self.port = _free_port()
        self.data = Databases(site["sql"], self.folder.name) if site.get("sql") else None
        env = {name: value for name, value in os.environ.items() if "proxy" not in name.lower()}
        env.update(
            HOME=str(self.folder / "home"),
            ASPNETCORE_URLS=f"http://127.0.0.1:{self.port}",
            # ให้เว็บเชื่อว่าคนใช้มาทาง https จะได้ไม่ส่งเราไปหา https ที่ไม่มีอยู่
            ASPNETCORE_FORWARDEDHEADERS_ENABLED="true",
            **_fixed_clock(clock),
        )
        env.update(site["env"])
        if self.data:
            try:
                self.data.adopt(self.folder / "site")
                env.update({name: self.data.point(value) for name, value in site["env"].items()})
            except (OSError, SqlError) as error:
                raise SiteError(f"The database could not be prepared:\n{error}") from None
        with self.log.open("wb") as log:
            self._process = subprocess.Popen(
                ["dotnet", program(site["project"]).name],
                cwd=self.folder / "site",
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=log,
                stderr=subprocess.STDOUT,
            )

    def __enter__(self) -> App:
        try:
            self._wait()
        except BaseException:
            self.close()
            raise
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def _wait(self) -> None:
        until = time.monotonic() + START_LIMIT
        while time.monotonic() < until:
            said = self.log.read_text("utf-8", "replace")
            if self._process.poll() is not None:
                raise SiteError(f"The site stopped while starting:\n{_reason(said)}")
            # เว็บที่กำหนดที่อยู่ไว้ในโค้ดจะไม่ฟังเรา ต้องอ่านเอาจากที่มันพิมพ์ออกมา
            told = re.findall(r"Now listening on: http://[^\s/]*:(\d+)", said)
            for port in {self.port, *map(int, told)}:
                try:
                    socket.create_connection(("127.0.0.1", port), 1).close()
                except OSError:
                    continue
                self.port = port
                return
            time.sleep(0.1)
        raise SiteError(f"The site opened no port in {START_LIMIT} seconds:\n{_reason(said)}")

    def close(self) -> None:
        self._process.kill()
        self._process.wait()
        if self.data:
            self.data.drop()
        shutil.rmtree(self.folder, ignore_errors=True)


def _add_missing(source: Path, target: Path) -> None:
    """เติมไฟล์ข้อมูลที่ publish ไม่ได้รวมให้ บางเว็บเปิดได้เฉพาะตอนรันจากโฟลเดอร์ของโปรเจค"""
    for path in source.iterdir():
        there = target / path.name
        if path.is_dir():
            if path.name not in ("bin", "obj", "node_modules") and not path.name.startswith("."):
                there.mkdir(exist_ok=True)
                _add_missing(path, there)
        elif not there.exists() and path.suffix not in (".cs", ".cshtml", ".csproj", ".razor"):
            shutil.copy2(path, there)


def _reason(said: str) -> str:
    """บรรทัดสำคัญที่สุดคือชื่อ error ซึ่งอยู่ก่อนรายการยาวๆ ว่าพังที่ไหน"""
    start = said.find("Unhandled exception. ")
    return said[start:][:2500] if start >= 0 else said[-2500:]


def _free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def _fixed_clock(clock: str) -> dict[str, str]:
    """ให้เว็บเห็นเวลาที่กำหนด หน้าที่โชว์วันที่จะได้เทียบกันได้ ส่วนตัวจับเวลายังเดินตามจริง"""
    found = glob.glob("/usr/lib/*/faketime/libfaketime.so.1")
    if not found:
        return {}
    return {
        "LD_PRELOAD": found[0],
        "FAKETIME": f"@{clock}",
        "FAKETIME_DONT_FAKE_MONOTONIC": "1",
        "DONT_FAKE_MONOTONIC": "1",
        "FAKETIME_FORCE_MONOTONIC_FIX": "0",
    }
