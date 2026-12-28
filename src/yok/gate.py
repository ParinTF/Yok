"""ท่อเชื่อมคอนเทนเนอร์ที่ไม่มีเน็ตกับของที่จำเป็นต้องใช้ คือที่โหลด package กับฐานข้อมูล

คอนเทนเนอร์ของ AI ไม่มีเน็ตเลย มีแค่ unix socket ไปหาคอนเทนเนอร์อีกตัวที่คุมปลายทางไว้
ไฟล์นี้รันอยู่ทั้งสองฝั่ง และใช้ได้แค่ของที่มากับ Python 3.8

    python3 gate.py in 3128 /run/yok-web/pipe               ฝั่ง AI: รับจากโปรแกรม ส่งเข้าท่อ
    python3 gate.py web /run/yok-web/pipe api.nuget.org:443  ฝั่งเน็ต: ต่อให้เฉพาะที่อยู่ที่บอก
    python3 gate.py sql /run/yok-sql/pipe                   ฝั่งฐานข้อมูล: ต่อให้แค่ SQL Server ข้างๆ
"""

from __future__ import annotations

import asyncio
import sys
from asyncio import StreamReader, StreamWriter
from collections.abc import Collection
from functools import partial

SQL_PORT = 1433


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


async def into(reader: StreamReader, writer: StreamWriter, pipe: str) -> None:
    await _join((reader, writer), await asyncio.open_unix_connection(pipe))


async def web(reader: StreamReader, writer: StreamWriter, allowed: Collection[str]) -> None:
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


async def sql(reader: StreamReader, writer: StreamWriter) -> None:
    try:
        there = await asyncio.open_connection("127.0.0.1", SQL_PORT)
    except OSError:
        writer.close()
    else:
        await _join((reader, writer), there)


async def main(side: str, *rest: str) -> None:
    if side == "in":
        port, pipe = rest
        server = await asyncio.start_server(partial(into, pipe=pipe), "127.0.0.1", int(port))
    else:
        pipe, *allowed = rest
        serve = partial(web, allowed=allowed) if side == "web" else sql
        server = await asyncio.start_unix_server(serve, pipe)
    async with server:
        await server.serve_forever()


if __name__ == "__main__":
    asyncio.run(main(*sys.argv[1:]))
