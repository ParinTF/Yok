"""เตรียมเครื่องให้พร้อมก่อนเริ่มงาน ลงของที่ repo ต้องใช้ครั้งเดียวแล้วเก็บเป็น image ไว้ใช้ซ้ำ

ขั้นนี้เป็นขั้นเดียวที่คอนเทนเนอร์ต่อเน็ตได้ และ AI ยังไม่ได้เข้ามายุ่ง มีแค่คำสั่งติดตั้ง
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable
from pathlib import Path

from .recipes import detect
from .sandbox import Sandbox, SandboxError, Snapshot, ensure_image, fetch_image, has_image

SETUP_TIMEOUT = 1800


def prepare(
    repo: Path,
    files: Snapshot,
    image: str | None = None,
    setup: str | None = None,
    tell: Callable[[str], None] = lambda setup: None,
) -> str:
    """คืนชื่อ image ที่มีทุกอย่างที่ repo ต้องใช้ setup เป็น None คือดูเอาจากไฟล์ใน repo"""
    recipe = detect(repo)
    base = fetch_image(image) if image else ensure_image(recipe.kind)
    command = recipe.setup if setup is None else setup
    if not command.strip():
        return base

    key = hashlib.sha256("\0".join([base, command]).encode())
    for path in recipe.inputs:
        key.update(path.relative_to(repo).as_posix().encode() + b"\0" + path.read_bytes())
    name = f"yok-ready:{key.hexdigest()[:12]}"
    if has_image(name):
        return name

    tell(command)
    with Sandbox(files, base, network=True, timeout=SETUP_TIMEOUT) as box:
        result = box.run(command)
        if result.exit_code:
            raise SandboxError(
                f"ลงของที่ repo ต้องใช้ไม่สำเร็จ\n$ {command}\n{result.output}\n\n"
                'บอกคำสั่งที่ถูกได้ด้วย --setup "คำสั่ง" หรือข้ามขั้นนี้ด้วย --setup ""'
            )
        box.save(name)
    return name
