"""หา connection string ของ SQL Server ในไฟล์ตั้งค่าของเว็บ และเปลี่ยนให้ชี้ไปที่เครื่องอื่น"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Callable, Iterator

PAIR = re.compile(r"""\s*([^=;]+?)\s*=\s*("(?:[^"]|"")*"|'(?:[^']|'')*'|[^;]*?)\s*(?:;|$)""")
SERVER = {"server", "data source", "address", "addr", "network address"}
DATABASE = {"database", "initial catalog"}
LOGIN = {"user id", "uid", "user", "password", "pwd", "integrated security", "trusted_connection"}
LOGIN |= {"authentication", "attachdbfilename", "initial file name", "extended properties"}
LOGIN |= {"user instance", "failover partner"}
OTHERS = {"host", "port", "sslmode", "ssl mode", "filename", "charset"}  # MySQL, PostgreSQL, SQLite

STRING = re.compile(r'"(?:[^"\\]|\\.)*"')


def parse(value: str) -> dict[str, str] | None:
    """แยกเป็นคู่ชื่อกับค่า คืน None ถ้าไม่ใช่ของ SQL Server"""
    found = {name.lower(): text for name, text in PAIR.findall(value)}
    if not (found.keys() & SERVER and found.keys() & DATABASE) or found.keys() & OTHERS:
        return None
    return found


def database(value: str) -> str:
    """ชื่อฐานข้อมูลที่ connection string นี้ใช้ ว่างถ้าไม่ใช่ของ SQL Server"""
    found = parse(value) or {}
    return next((found[name].strip("'\"") for name in DATABASE if name in found), "")


def point(value: str, server: str, name: str, password: str) -> str:
    """เปลี่ยนเฉพาะว่าต่อไปที่ไหนด้วยชื่ออะไร ค่าอื่นเช่น Encrypt คงไว้ เพราะเว็บจริงก็ใช้ค่านั้น"""
    kept = "".join(
        f"{key}={text};"
        for key, text in PAIR.findall(value)
        if key.lower() not in SERVER | DATABASE | LOGIN
    )
    return f"Server={server};Database={name};User Id=sa;Password={password};{kept}"


def _files(folder: Path) -> Iterator[Path]:
    """ไฟล์ตั้งค่าที่อยู่ข้างตัวเว็บ เว้นไฟล์ที่ .NET สร้างเอง"""
    for path in sorted(folder.glob("*.json")):
        if not path.name.endswith((".deps.json", ".runtimeconfig.json")):
            yield path


def find(folder: Path) -> list[str]:
    """ชื่อฐานข้อมูลทั้งหมดที่ไฟล์ตั้งค่าในโฟลเดอร์นี้พูดถึง"""
    names = []
    for path in _files(folder):
        for text in STRING.findall(path.read_text("utf-8-sig", "replace")):
            names.append(database(_decode(text)))
    return list(dict.fromkeys(filter(None, names)))


def rewrite(folder: Path, change: Callable[[str], str]) -> None:
    """แก้ในไฟล์ตรงๆ เพราะโค้ดเก่าจำนวนมากอ่าน appsettings.json เอง ตั้งผ่านตัวแปรแล้วไม่เห็นผล"""

    def swap(found: re.Match[str]) -> str:
        value = _decode(found.group())
        return json.dumps(change(value)) if database(value) else found.group()

    for path in _files(folder):
        before = path.read_text("utf-8-sig", "replace")
        after = STRING.sub(swap, before)
        if after != before:
            path.write_text(after, "utf-8")


def _decode(text: str) -> str:
    try:
        return json.loads(text, strict=False)
    except ValueError:
        return ""
