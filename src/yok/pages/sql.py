"""คุยกับ SQL Server ด้วยโปรโตคอลของมันเอง (TDS 7.4) ใช้แค่ของที่มากับ Python

image ของ .NET แต่ละรุ่นไม่มีโปรแกรมต่อฐานข้อมูลตัวไหนที่ใช้ได้เหมือนกัน ส่วนที่เราต้องการก็มีแค่
ส่งคำสั่ง SQL ไป กับอ่านกลับมาทีละแถวที่มีช่องเดียวเป็น nvarchar

รูปแบบข้อมูลมาจากเอกสาร MS-TDS ของ Microsoft
"""

from __future__ import annotations

import socket
import struct
from typing import Iterator

BATCH, LOGIN, PRELOGIN = 0x01, 0x10, 0x12
PACKET = 4096
LIMIT = 300  # วินาทีที่รอคำสั่งหนึ่งชุด


class SqlError(Exception):
    """SQL Server ตอบว่าทำตามคำสั่งไม่ได้"""


class SqlServer:
    def __init__(self, port: int, password: str, host: str = "127.0.0.1") -> None:
        self._address = (host, port)
        self._password = password

    def run(self, sql: str, database: str = "master") -> list[str]:
        """รันคำสั่งหนึ่งชุด คืนช่องแรกของทุกแถว ค่าที่เป็น NULL คืนเป็นข้อความว่าง"""
        with socket.create_connection(self._address, LIMIT) as line:
            _send(line, PRELOGIN, _prelogin())
            _receive(line)
            _send(line, LOGIN, _login(self._password, database))
            _rows(_receive(line))
            # หัวที่บอกว่าไม่ได้อยู่ใน transaction ต้องมีทุกครั้งตั้งแต่ TDS 7.2
            _send(line, BATCH, struct.pack("<IIHQI", 22, 18, 2, 0, 1) + sql.encode("utf-16-le"))
            return _rows(_receive(line))


def quote(name: str) -> str:
    """ชื่อตารางหรือฐานข้อมูลที่ใส่ใน SQL ได้อย่างปลอดภัย"""
    return "[" + name.replace("]", "]]") + "]"


def text(value: str) -> str:
    return "N'" + value.replace("'", "''") + "'"


def _send(line: socket.socket, kind: int, data: bytes) -> None:
    room = PACKET - 8
    parts = [data[start : start + room] for start in range(0, len(data), room)]
    for number, part in enumerate(parts, 1):
        last = number == len(parts)
        line.sendall(struct.pack(">BBHHBB", kind, last, len(part) + 8, 0, number % 256, 0) + part)


def _receive(line: socket.socket) -> bytes:
    data = b""
    while True:
        _, last, size = struct.unpack(">BBH", _exactly(line, 8)[:4])
        data += _exactly(line, size - 8)
        if last & 1:
            return data


def _exactly(line: socket.socket, size: int) -> bytes:
    data = b""
    while len(data) < size:
        part = line.recv(size - len(data))
        if not part:
            raise SqlError("SQL Server closed the connection")
        data += part
    return data


def _prelogin() -> bytes:
    # บอกว่าเราเข้ารหัสไม่เป็น ท่อที่ใช้คุยกันอยู่ในเครื่องเดียวกันอยู่แล้ว
    options = [
        (0, b"\x10\x00\x00\x00\x00\x00"),
        (1, b"\x02"),
        (2, b"\x00"),
        (3, bytes(4)),
        (4, b"\x00"),
    ]
    start = len(options) * 5 + 1
    head, body = b"", b""
    for token, value in options:
        head += struct.pack(">BHH", token, start + len(body), len(value))
        body += value
    return head + b"\xff" + body


def _login(password: str, database: str) -> bytes:
    # สลับครึ่งบนล่างของแต่ละ byte แล้ว XOR ตามที่ MS-TDS กำหนด
    hidden = bytes(((b << 4 | b >> 4) & 0xFF) ^ 0xA5 for b in password.encode("utf-16-le"))
    plain = {1: "sa", 3: "yok", 8: database}
    fields = [plain.get(place, "").encode("utf-16-le") for place in range(9)]
    fields[2] = hidden
    offsets, body, start = b"", b"", 94
    for field in fields:
        offsets += struct.pack("<HH", start + len(body), len(field) // 2)
        body += field
    offsets += bytes(6) + struct.pack("<HH", start + len(body), 0) * 3 + bytes(4)
    settings = struct.pack("<IIIII4BiI", 0x74000004, PACKET, 7, 0, 0, 0xE0, 0x03, 0, 0, 0, 0x409)
    return struct.pack("<I", start + len(body)) + settings + offsets + body


def _rows(data: bytes) -> list[str]:
    """อ่านคำตอบทีละชิ้น เก็บเฉพาะแถวกับ error"""
    found: list[str] = []
    errors: list[str] = []
    wide: list[bool] = []  # ช่องไหนเป็น nvarchar(max) ซึ่งส่งมาเป็นท่อนๆ
    at = 0
    while at < len(data):
        token = data[at]
        at += 1
        if token == 0x81:
            wide, at = _columns(data, at)
        elif token in (0xD1, 0xD2):
            missing = b""
            if token == 0xD2:
                size = (len(wide) + 7) // 8
                missing, at = data[at : at + size], at + size
            values = []
            for place, long in enumerate(wide):
                if missing and missing[place // 8] >> place % 8 & 1:
                    values.append("")
                else:
                    value, at = _value(data, at, long)
                    values.append(value)
            found.append(values[0])
        elif token in (0xFD, 0xFE, 0xFF):
            at += 12
        elif token == 0x79:
            at += 4
        elif token in (0xA9, 0xAA, 0xAB, 0xAD, 0xE3):
            size = struct.unpack_from("<H", data, at)[0]
            if token == 0xAA:
                number, _, _, letters = struct.unpack_from("<iBBH", data, at + 2)
                said = data[at + 10 : at + 10 + letters * 2].decode("utf-16-le")
                errors.append(f"SQL Server error {number}: {said}")
            at += 2 + size
        else:
            raise SqlError(f"Cannot read what SQL Server sent (token {token:#x})")
    if errors:
        raise SqlError("\n".join(errors))
    return found


def _columns(data: bytes, at: int) -> tuple[list[bool], int]:
    count = struct.unpack_from("<H", data, at)[0]
    at += 2
    wide = []
    for _ in range(0 if count == 0xFFFF else count):
        kind, size = struct.unpack_from("<BH", data, at + 6)
        if kind != 0xE7:
            raise SqlError(f"Expected an nvarchar column, got type {kind:#x}")
        wide.append(size == 0xFFFF)
        at += 14  # 4 ชนิดของผู้ใช้ 2 ธง 1 ชนิด 2 ขนาด 5 วิธีเรียงตัวอักษร
        at += 1 + data[at] * 2
    return wide, at


def _value(data: bytes, at: int, wide: bool) -> tuple[str, int]:
    if not wide:
        size = struct.unpack_from("<H", data, at)[0]
        at += 2
        if size == 0xFFFF:
            return "", at
        return data[at : at + size].decode("utf-16-le"), at + size
    whole = struct.unpack_from("<Q", data, at)[0]
    at += 8
    if whole == 0xFFFFFFFFFFFFFFFF:
        return "", at
    parts = b"".join(_chunks(data, at))
    # แต่ละท่อนมีตัวบอกขนาด 4 byte นำหน้า และปิดท้ายด้วยท่อนที่ขนาดเป็น 0
    pieces = sum(1 for _ in _chunks(data, at))
    return parts.decode("utf-16-le"), at + len(parts) + 4 * (pieces + 1)


def _chunks(data: bytes, at: int) -> Iterator[bytes]:
    while True:
        size = struct.unpack_from("<I", data, at)[0]
        at += 4
        if not size:
            return
        yield data[at : at + size]
        at += size
