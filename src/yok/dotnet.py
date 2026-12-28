"""ดูจากไฟล์ใน repo ว่าเว็บอยู่ตรงไหน ใช้ .NET รุ่นอะไร และต้องโหลดของจากที่ไหนบ้าง"""

from __future__ import annotations

import re
import shlex
from collections.abc import Iterable, Sequence
from pathlib import Path

from .pages import connections
from .recipes import find
from .session import JobError

NEW = "net10.0"

# รุ่นเก่าที่เปิดเว็บให้ได้ กับ SDK ที่ใช้
OLD = {
    "netcoreapp3.0": "3.1-focal",
    "netcoreapp3.1": "3.1-focal",
    "net5.0": "5.0-focal",
    "net6.0": "6.0-jammy",
    "net7.0": "7.0-jammy",
    "net8.0": "8.0-noble",
    "net9.0": "9.0-noble",
}

# ที่โหลด package กับที่ค้นชื่อ package
NUGET = ("api.nuget.org:443", "azuresearch-usnc.nuget.org:443", "azuresearch-ussc.nuget.org:443")

# ที่ที่ libman โหลด library ของหน้าเว็บมาตอน build
LIBMAN = {
    "cdnjs": ("api.cdnjs.com:443", "cdnjs.cloudflare.com:443"),
    "jsdelivr": ("cdn.jsdelivr.net:443", "data.jsdelivr.com:443"),
    "unpkg": ("unpkg.com:443",),
}


def label(framework: str) -> str:
    """ชื่อที่คนเรียก เช่น netcoreapp3.1 เป็น .NET Core 3.1"""
    if framework.startswith("netcoreapp"):
        return f".NET Core {framework.removeprefix('netcoreapp')}"
    return f".NET {framework.removeprefix('net').removesuffix('.0')}"


def find_site(repo: Path, wanted: str = "") -> tuple[str, str]:
    """คืนไฟล์ .csproj ของเว็บกับรุ่นของ .NET ที่มันใช้อยู่"""
    if wanted and not (repo / wanted).is_file():
        raise JobError(f"ไม่พบ {wanted} ใน {repo}")
    sites = [path for path in find(repo, "*.csproj") if _is_site(_read(path))]
    names = [wanted] if wanted else sorted(path.relative_to(repo).as_posix() for path in sites)
    if not names:
        raise JobError("ไม่พบเว็บ ASP.NET Core ใน repo นี้")
    if len(names) > 1:
        raise JobError("มีเว็บหลายตัว เลือกตัวที่จะเทียบด้วย --project\n" + "\n".join(names))
    old = _framework(repo, names[0])
    if old not in OLD:
        able = ", ".join(map(label, OLD))
        raise JobError(f"{names[0]} ใช้ {old or 'รุ่นที่อ่านไม่ออก'} ตอนนี้อัปเกรดได้จาก {able}")
    return Path(names[0]).as_posix(), old


def _is_site(text: str) -> bool:
    return "Microsoft.NET.Sdk.Web" in text and not _is_test(text)


def _is_test(text: str) -> bool:
    return "Microsoft.NET.Test.Sdk" in text


def _framework(repo: Path, project: str) -> str:
    """รุ่นที่เขียนไว้ใน .csproj หรือใน Directory.Build.props ที่อยู่เหนือขึ้นไป"""
    above = [folder / "Directory.Build.props" for folder in Path(project).parents]
    for path in (repo / name for name in (project, *above)):
        if path.is_file():
            if found := re.search(r"<TargetFrameworks?>\s*([\w.]+)", _read(path)):
                return found.group(1)
    return ""


def find_tests(repo: Path, project: str) -> list[str]:
    """เทสต์ที่ repo มีอยู่แล้วและเกี่ยวกับเว็บนี้ เป็นไฟล์ที่สั่ง dotnet test ได้"""
    tests = [path for path in find(repo, "*.csproj") if _is_test(_read(path))]
    name = Path(project).name
    # solution ที่อยู่ใกล้เว็บที่สุดคืออันที่รวมของที่เกี่ยวกันไว้แล้ว
    for folder in Path(project).parents:
        for solution in sorted((repo / folder).glob("*.sln*")):
            text = _read(solution)
            if name in text and any(path.name in text for path in tests):
                return [solution.relative_to(repo).as_posix()]
    return sorted(path.relative_to(repo).as_posix() for path in tests if name in _read(path))


def restore(project: str, tests: Sequence[str]) -> str:
    """คำสั่งลง package ของเว็บให้ได้ก่อน ส่วนของเทสต์ถ้าลงไม่ได้ก็แค่ไม่มีเทสต์ไว้เทียบ"""
    extra = [f" && (dotnet restore {shlex.quote(test)} || true)" for test in tests]
    return f"dotnet restore {shlex.quote(project)}{''.join(extra)}"


def sources(repo: Path) -> list[str]:
    """ที่โหลดของที่ repo บอกไว้เองก่อน AI เข้ามา คือใน nuget.config กับ libman.json"""
    hosts: list[str] = []
    for path in find(repo, "*.[cC]onfig"):
        if path.name.lower() == "nuget.config":
            hosts += [
                f"{host}:443" for host in re.findall(r'value="https://([\w.-]+)', _read(path))
            ]
    for path in find(repo, "libman.json"):
        text = _read(path)
        hosts += [host for name, places in LIBMAN.items() if f'"{name}"' in text for host in places]
    return list(dict.fromkeys(hosts))


def databases(repo: Path, project: str, settings: Iterable[str] = ()) -> list[str]:
    """ชื่อฐานข้อมูลของ SQL Server ที่เว็บนี้ใช้ ว่างถ้าไม่ได้ใช้"""
    client = re.compile(r"SqlClient|EntityFrameworkCore\.SqlServer")
    files = [*find(repo, "*.csproj"), *find(repo, "*.props")]
    if not any(client.search(_read(path)) for path in files):
        return []
    names = connections.find((repo / project).parent)
    names += filter(None, map(connections.database, settings))
    if not names and (inside := hard_coded(repo)):
        raise JobError(
            f"connection string เขียนไว้ในโค้ดเลย ({', '.join(inside)})\n"
            "ย้ายไปไว้ใน appsettings.json ก่อน จะได้เปลี่ยนให้ไปใช้ฐานข้อมูลทดสอบได้\n"
            "ถ้าหน้าที่จะเทียบไม่ต้องใช้ฐานข้อมูล ให้ใส่ --db none"
        )
    return list(dict.fromkeys(names))


def hard_coded(repo: Path) -> list[str]:
    """ไฟล์โค้ดที่เขียน connection string ไว้ข้างในเลย ซึ่งเปลี่ยนให้ไปที่อื่นไม่ได้"""
    text = re.compile(r'"([^"\n]*)"')
    return sorted(
        path.relative_to(repo).as_posix()
        for path in find(repo, "*.cs")
        if any(map(connections.database, text.findall(_read(path))))
    )


def without_sdk_pin(repo: Path) -> dict[str, bytes]:
    """global.json มักบังคับ SDK เลขเป๊ะๆ ซึ่ง image ไม่มี ตอนเปิดรุ่นเก่าจึงเอาข้อบังคับนั้นออก"""
    sdk = r'"sdk"\s*:\s*\{[^}]*\}'
    pin = re.compile(rf"{sdk}\s*,|,?\s*{sdk}")
    return {
        path.relative_to(repo).as_posix(): pin.sub("", _read(path)).encode()
        for path in find(repo, "global.json")
    }


def _read(path: Path) -> str:
    return path.read_text("utf-8-sig", "replace")
