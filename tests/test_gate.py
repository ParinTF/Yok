"""ช่องออกเน็ตของ AI ต้องไปได้เฉพาะที่ที่อนุญาต"""

import asyncio
import sys
from functools import partial

import pytest

from yok import gate
from yok.lab import Lab
from yok.sandbox import snapshot


@pytest.mark.skipif(sys.platform == "win32", reason="gate รันในคอนเทนเนอร์ Linux เท่านั้น")
def test_only_allowed_addresses_are_connected(tmp_path):
    async def shout(reader, writer):
        writer.write((await reader.readexactly(5)).upper())
        writer.close()

    async def play():
        pipe = str(tmp_path / "gate")
        there = await asyncio.start_server(shout, "127.0.0.1", 0)
        address = f"127.0.0.1:{there.sockets[0].getsockname()[1]}"
        allowed = {address, "127.0.0.1:1"}
        await asyncio.start_unix_server(partial(gate.outside, allowed=allowed), pipe)
        door = await asyncio.start_server(partial(gate.inside, pipe=pipe), "127.0.0.1", 0)

        async def ask(line):
            reader, writer = await asyncio.open_connection(*door.sockets[0].getsockname())
            writer.write(f"{line} HTTP/1.1\r\nHost: x\r\n\r\nhello".encode())
            return (await reader.read()).decode()

        asked = (f"CONNECT {address}", "CONNECT example.com:443", f"GET http://{address}/")
        return [await ask(line) for line in (*asked, "CONNECT 127.0.0.1:1")]

    allowed, stranger, plain, closed = asyncio.run(asyncio.wait_for(play(), 20))
    assert allowed == "HTTP/1.1 200 Connected\r\n\r\nHELLO"
    assert stranger.startswith("HTTP/1.1 403") and plain.startswith("HTTP/1.1 403")
    assert closed.startswith("HTTP/1.1 502")


def test_the_gate_is_the_only_way_out_of_the_container(shop, image):
    probe = """python - <<'EOF'
import socket, urllib.request
def told(work):
    try:
        work()
    except OSError as error:
        return str(error)
print(told(lambda: urllib.request.urlopen("https://example.com/", timeout=5)))
print(told(lambda: urllib.request.urlopen("https://nowhere.invalid/", timeout=5)))
print(told(lambda: socket.create_connection(("1.1.1.1", 443), 3)))
EOF"""
    with Lab(snapshot(shop), image, allowed=["nowhere.invalid:443"]) as lab, lab.box() as box:
        stranger, allowed, direct = box.run(probe).output.splitlines()
    assert "403 Not on the list of allowed hosts" in stranger
    assert "502" in allowed  # ผ่านด่านไปได้ แค่ปลายทางไม่มีจริง
    assert "unreachable" in direct
