"""ฐานข้อมูลของเว็บที่เปิดอยู่หนึ่งครั้ง

ทุกครั้งที่เปิดเว็บได้ฐานข้อมูลใหม่ที่มีข้อมูลเริ่มต้นชุดเดิม พอใช้เว็บเสร็จก็อ่านดูได้ว่าเว็บจดอะไรลงไป
หน้าเว็บที่เหมือนกันทุกตัวอักษรอาจบันทึกข้อมูลไม่เหมือนกันก็ได้ เช่น ปี 2569 กับ 2026
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from .connections import database, point, rewrite
from .sql import SqlError, SqlServer, quote, text

FILES = "/var/opt/mssql/data"
MOST_TABLES = 60
MOST_ROWS = 500

# ตารางที่ไม่ใช่ข้อมูลของเว็บ อันแรกจดเลขรุ่นของ EF Core ซึ่งต้องเปลี่ยนอยู่แล้ว
SKIP = {"__EFMigrationsHistory", "sysdiagrams"}

DATES = {"date", "datetime", "datetime2", "datetimeoffset", "smalldatetime", "time"}
BINARY = {"binary", "image", "varbinary"}
AS_TEXT = {"", "ntext", "sql_variant", "text", "xml"}  # ชื่อว่างคือชนิดพิเศษ เช่น geography

# ใช้เรียงแถว ถ้ารหัสหลักเป็นค่าสุ่ม ลำดับแถวจะได้ไม่สุ่มตาม
RANDOM = re.compile(r"[0-9A-Fa-f]{8}-[0-9A-Fa-f-]{27}|\d\d:\d\d:\d\d[.\d]*")


class Databases:
    def __init__(self, settings: dict[str, Any], token: str) -> None:
        self._server = SqlServer(settings["port"], settings["password"])
        self._password = settings["password"]
        self._seeds = set(settings["seeds"])  # ชื่อฐานข้อมูลที่มีข้อมูลเริ่มต้นเก็บไว้ให้
        self._token = token
        self._fresh: dict[str, str] = {}  # ชื่อที่เว็บเรียก กับชื่อจริงของรอบนี้

    def adopt(self, folder: Path) -> None:
        """เปลี่ยนไฟล์ตั้งค่าของเว็บในโฟลเดอร์นี้ให้มาใช้ฐานข้อมูลของรอบนี้"""
        rewrite(folder, self.point)

    def point(self, value: str) -> str:
        name = database(value)
        if not name:
            return value
        if name not in self._fresh:
            self._fresh[name] = f"{name}_{self._token}"
            if name in self._seeds:
                self._restore(name, self._fresh[name])
        # ห้ามเขียน ,1433 ต่อท้าย บน Linux ที่ตั้งภาษาไทย SqlClient 1.1 ของ .NET Core 3.1 จะหาเครื่องไม่เจอ
        return point(value, "127.0.0.1", self._fresh[name], self._password)

    def _restore(self, seed: str, fresh: str) -> None:
        found = self._server.run(
            "SELECT CONVERT(nvarchar(300), f.name) FROM sys.master_files f "
            f"WHERE f.database_id = DB_ID({text(seed)}) ORDER BY f.file_id"
        )
        moves = ", ".join(
            f"MOVE {text(name)} TO {text(f'{FILES}/{fresh}_{place}')}"
            for place, name in enumerate(found)
        )
        self._server.run(
            f"RESTORE DATABASE {quote(fresh)} FROM DISK = {text(f'{FILES}/{seed}.yok.bak')} "
            f"WITH {moves}"
        )

    def drop(self) -> None:
        for fresh in self._fresh.values():
            name = quote(fresh)
            try:
                self._server.run(
                    f"IF DB_ID({text(fresh)}) IS NOT NULL BEGIN "
                    f"ALTER DATABASE {name} SET SINGLE_USER WITH ROLLBACK IMMEDIATE; "
                    f"DROP DATABASE {name}; END"
                )
            except (OSError, SqlError):
                pass  # เหลือค้างไว้ก็ไม่ทำให้รอบหน้าผิด คอนเทนเนอร์นี้ถูกลบตอนจบงานอยู่แล้ว

    # ---- อ่านว่าเว็บจดอะไรลงไป ----

    def changed(self) -> list[str]:
        """ตารางที่มีอะไรให้เทียบ"""
        names = []
        for database_ in self._fresh:
            for table in self._tables(database_):
                name = table if len(self._fresh) == 1 else f"{database_}.{table}"
                if self.rows(name):
                    names.append(name)
        return names[:MOST_TABLES]

    def _tables(self, name: str) -> list[str]:
        found = self._run(
            name,
            "SELECT CONVERT(nvarchar(300), s.name + N'.' + t.name) FROM sys.tables t "
            "JOIN sys.schemas s ON s.schema_id = t.schema_id WHERE t.is_ms_shipped = 0 ORDER BY 1",
        )
        return [table for table in found if table.partition(".")[2] not in SKIP]

    def _run(self, name: str, sql: str) -> list[str]:
        exists = self._server.run(f"SELECT CONVERT(nvarchar(9), DB_ID({text(self._fresh[name])}))")
        return self._server.run(sql, self._fresh[name]) if exists[0] else []

    def rows(self, wanted: str) -> list[str] | None:
        """ข้อมูลในตาราง ถ้ามีข้อมูลเริ่มต้นจะเอาเฉพาะแถวที่เว็บเปลี่ยน คืน None ถ้าไม่มีตารางนี้"""
        *given, schema, table = wanted.rsplit(".", 2) if "." in wanted else ("dbo", wanted)
        name = given[0] if given else next(iter(self._fresh), "")
        if name not in self._fresh or f"{schema}.{table}" not in self._tables(name):
            return None
        place = f"{quote(schema)}.{quote(table)}"
        columns = self._run(
            name,
            "SELECT CONVERT(nvarchar(300), COALESCE(TYPE_NAME(c.system_type_id), N'') + N'|' + "
            f"c.name) FROM sys.columns c WHERE c.object_id = OBJECT_ID({text(place)}) "
            "ORDER BY c.column_id",
        )
        # rowversion คือตัวนับของ SQL Server เอง ไม่ใช่สิ่งที่เว็บจด
        shown = [_column(*column.split("|", 1)) for column in columns]
        fields = ", ".join(filter(None, shown))
        inside = f"SELECT {fields} FOR JSON PATH, INCLUDE_NULL_VALUES, WITHOUT_ARRAY_WRAPPER"
        query = f"SELECT ({inside}) AS line FROM {{}}.{place} t"
        now = query.format(quote(self._fresh[name]))
        if name in self._seeds:
            before = query.format(quote(name))
            try:
                added = self._run(name, f"{now} EXCEPT {before}")
                gone = self._run(name, f"{before} EXCEPT {now}")
            except SqlError:
                pass  # รุ่นใหม่เปลี่ยนรูปร่างตาราง เทียบกับของเดิมทีละแถวไม่ได้ ดูทั้งตารางแทน
            else:
                return [*_sorted(added), *(f"(gone) {row}" for row in _sorted(gone))][:MOST_ROWS]
        return _sorted(self._run(name, now))[:MOST_ROWS]


def _column(kind: str, name: str) -> str:
    column = f"t.{quote(name)}"
    if kind == "timestamp":
        return ""
    if kind in DATES:  # แบบ 121 แยกวันกับเวลาด้วยเว้นวรรค เวลาที่ไม่นิ่งจะได้ไม่พาวันที่หายไปด้วย
        column = f"CONVERT(nvarchar(40), {column}, 121)"
    elif kind in BINARY:
        whole = f"CONVERT(varbinary(max), {column})"
        column = f"CONVERT(nvarchar(40), HASHBYTES('MD5', {whole}), 2)"
    elif kind in AS_TEXT:
        column = f"CONVERT(nvarchar(max), {column})"
    return f"{column} AS {quote(name)}"


def _sorted(rows: list[str]) -> list[str]:
    return sorted(rows, key=lambda row: (RANDOM.sub("", row), row))
