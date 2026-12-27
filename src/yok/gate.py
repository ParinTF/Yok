"""ช่องออกเน็ตช่องเดียวของ AI ตอนอัปเกรด ไปได้เฉพาะที่ที่อนุญาต เช่น ที่โหลด package

คอนเทนเนอร์ของ AI ไม่มีเน็ตเลย มีแค่ท่อ (unix socket) ไปหาอีกคอนเทนเนอร์ที่ต่อเน็ตได้
ไฟล์นี้รันอยู่ทั้งสองฝั่ง และใช้ได้แค่ของที่มากับ Python 3.8

    python3 gate.py in                       ฝั่ง AI: รับจากโปรแกรม ส่งเข้าท่อ
    python3 gate.py out api.nuget.org:443    ฝั่งที่มีเน็ต: รับจากท่อ ส่งต่อให้เฉพาะที่อยู่ที่บอก
"""

from __future__ import annotations

import asyncio
import sys
from asyncio import StreamReader, StreamWriter
from collections.abc import Collection

FOLDER = "/run/yok"  # โฟลเดอร์ที่ทั้งสองคอนเทนเนอร์เห็นร่วมกัน
PIPE = f"{FOLDER}/gate"
PORT = 3128


async def _copy(source: StreamReader, target: StreamWriter) -> None:
    try:
        while data := await source.read(65536):
            target.write(data)
            await target.drain()
        target.write_eof()
    except OSError:
        pass  # อีกฝั่งวางสายไปก่อน


async def _join(one: tuple[StreamReader, StreamWriter], two: tuple[StreamReader, StreamWriter]):
    await asyncio.gather(_copy(one[0], two[1]), _copy(two[0], one[1]))
    one[1].close()
    two[1].close()


async def inside(reader: StreamReader, writer: StreamWriter, pipe: str = PIPE) -> None:
    await _join((reader, writer), await asyncio.open_unix_connection(pipe))


async def outside(reader: StreamReader, writer: StreamWriter, allowed: Collection[str]) -> None:
    """คุยแบบ HTTP proxy: โปรแกรมขอ CONNECT ที่อยู่ ถ้าอนุญาตก็ต่อสายให้ ข้างในเป็น TLS เราไม่อ่าน"""
    verb, address = (await reader.readuntil(b"\r\n\r\n")).decode("latin-1").split()[:2]
    there = None
    if verb != "CONNECT" or address.lower() not in allowed:
        answer = "403 Not on the list of allowed hosts"
    else:
        host, _, port = address.rpartition(":")
        try:
            there = await asyncio.open_connection(host, int(port))
            answer = "200 Connected"
        except OSError as error:
            answer = f"502 {error.strerror or 'No connection'}"
    writer.write(f"HTTP/1.1 {answer}\r\n\r\n".encode("latin-1", "replace"))
    if there:
        await _join((reader, writer), there)
    else:
        writer.close()


async def main(side: str, *allowed: str) -> None:
    if side == "in":
        server = await asyncio.start_server(inside, "127.0.0.1", PORT)
    else:
        server = await asyncio.start_unix_server(lambda r, w: outside(r, w, allowed), PIPE)
    async with server:
        await server.serve_forever()


if __name__ == "__main__":
    asyncio.run(main(*sys.argv[1:]))
