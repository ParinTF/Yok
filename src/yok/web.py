"""หน้าเว็บดูงานแบบสดและย้อนหลัง อ่านจาก trace.jsonl อย่างเดียว สั่งงานจากหน้าเว็บไม่ได้"""

from __future__ import annotations

import json
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, unquote, urlsplit

PORT = 8765
PAGE = Path(__file__).parent / "page"

POLICY = (
    "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; "
    "font-src data:; connect-src 'self'; base-uri 'none'; form-action 'none'"
)


class Server(ThreadingHTTPServer):
    daemon_threads = True
    # บน Windows ตัวเลือกนี้แปลว่าให้สองโปรแกรมใช้พอร์ตเดียวกันได้ หน้าเว็บจะไปโผล่ผิดงาน
    allow_reuse_address = os.name != "nt"
    out: Path

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.server_port}/"


def start(out: Path, port: int = PORT) -> Server:
    """เปิดเซิร์ฟเวอร์ไว้เบื้องหลัง เข้าได้จากเครื่องนี้เท่านั้น"""
    try:
        server = Server(("127.0.0.1", port), _Handler)
    except OSError:  # พอร์ตถูกใช้อยู่ ให้ระบบเลือกพอร์ตว่างแทน
        server = Server(("127.0.0.1", 0), _Handler)
    server.out = out
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def single_file(folder: Path) -> str:
    """หน้าเว็บที่มีข้อมูลของงานเดียวฝังอยู่ในตัว"""
    return page({"id": folder.name, "events": events(folder)})


def page(embedded: dict[str, Any] | None = None) -> str:
    html = (PAGE / "index.html").read_text(encoding="utf-8")
    fonts = (PAGE / "fonts.css").read_text(encoding="utf-8")
    # ข้อความจาก AI อาจมี </script> อยู่ข้างใน ถ้าไม่แปลง < มันจะหลุดออกมาเป็นโค้ดได้
    data = json.dumps(embedded, ensure_ascii=False).replace("<", "\\u003c")
    return html.replace("/*FONTS*/", fonts).replace("/*EMBEDDED*/ null", data)


def events(folder: Path, after: int = 0) -> list[dict[str, Any]]:
    lines = (folder / "trace.jsonl").read_text(encoding="utf-8").split("\n")
    # บรรทัดสุดท้ายอาจกำลังถูกเขียนอยู่ เอาเฉพาะที่จบบรรทัดแล้ว
    return [json.loads(line) for line in lines[after:-1]]


def runs(out: Path) -> list[dict[str, Any]]:
    """งานทั้งหมด ใหม่สุดก่อน"""
    found = []
    for trace in sorted(out.glob("*/trace.jsonl"), reverse=True):
        with trace.open(encoding="utf-8") as lines:
            first = lines.readline()
        if first.endswith("\n"):
            start = json.loads(first)
            found.append(
                {"id": trace.parent.name, "bug": start["bug"], "started": start["started"]}
            )
    return found


class _Handler(BaseHTTPRequestHandler):
    server: Server

    def do_GET(self) -> None:
        # เว็บอื่นที่แอบชี้ชื่อโดเมนมาที่เครื่องนี้จะติดตรงนี้ อ่านโค้ดของเราไม่ได้
        host = (self.headers.get("Host") or "").rsplit(":", 1)[0]
        if host not in ("127.0.0.1", "localhost"):
            return self._send(403, "text/plain", "เข้าได้จากเครื่องนี้เท่านั้น")
        link = urlsplit(self.path)
        parts = [unquote(part) for part in link.path.strip("/").split("/")]
        if parts == [""]:
            return self._send(200, "text/html", page())
        if parts == ["api", "runs"]:
            return self._json(runs(self.server.out))
        if len(parts) == 3 and parts[:2] == ["api", "runs"]:
            # เทียบกับชื่อที่มีจริง จะได้ไม่มีใครใช้ ../ ออกไปอ่านไฟล์นอกโฟลเดอร์
            for trace in self.server.out.glob("*/trace.jsonl"):
                if trace.parent.name == parts[2]:
                    after = parse_qs(link.query).get("after", ["0"])[0]
                    return self._json(events(trace.parent, int(after) if after.isdigit() else 0))
        return self._send(404, "text/plain", "ไม่พบหน้านี้")

    def _json(self, data: Any) -> None:
        self._send(200, "application/json", json.dumps(data, ensure_ascii=False))

    def _send(self, status: int, kind: str, text: str) -> None:
        body = text.encode()
        self.send_response(status)
        self.send_header("Content-Type", f"{kind}; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Content-Security-Policy", POLICY)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_: object) -> None:
        pass
