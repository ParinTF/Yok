"""ห้องตรวจของงานหนึ่งงาน ทุกคอนเทนเนอร์ที่เปิดจากที่นี่เริ่มจาก repo ชุดเดียวกัน"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from uuid import uuid4

from .sandbox import Sandbox, SandboxError, Snapshot, remove_all

STEP_TIMEOUT = 120
TEST_TIMEOUT = 600

# bash ใช้สองรหัสนี้บอกว่ารันคำสั่งไม่ได้เลย ซึ่งไม่ใช่เทสต์ล้ม
NOT_RUN = (126, 127)


@dataclass(frozen=True)
class Verdict:
    ok: bool
    output: str
    exit_code: int = 0

    @property
    def could_not_run(self) -> bool:
        return self.exit_code in NOT_RUN


class Lab:
    def __init__(self, files: Snapshot, image: str, *, network: bool = False) -> None:
        self.network = network
        self._files = files
        self._image = image
        self._label = f"yok={uuid4().hex}"
        self._closed = False

    def box(self, *patches: bytes) -> Sandbox:
        """คอนเทนเนอร์ใหม่ที่ใส่ patches ไว้แล้ว ใช้กับ with"""
        if self._closed:
            raise SandboxError("งานนี้ปิดไปแล้ว")
        return Sandbox(
            self._files,
            self._image,
            patches=patches,
            label=self._label,
            network=self.network,
            timeout=STEP_TIMEOUT,
        )

    def check(self, commands: Sequence[str], *patches: bytes) -> Verdict:
        """รันคำสั่งทีละอันในสำเนาสะอาด หยุดที่อันแรกที่ไม่ผ่าน"""
        output = ""
        with self.box(*patches) as clean:
            for command in commands:
                result = clean.run(command, timeout=TEST_TIMEOUT)
                output = f"$ {command}\nexit code: {result.exit_code}\n{result.output}"
                if result.exit_code:
                    return Verdict(False, output, result.exit_code)
        return Verdict(True, output)

    def combine(self, *patches: bytes) -> bytes:
        """รวมหลาย patch ให้เป็นอันเดียวเทียบกับ repo เดิม"""
        with self.box() as box:
            for patch in filter(None, patches):
                box.apply(patch)
            return box.diff()

    def close(self) -> None:
        self._closed = True  # ตัวที่ยังวิ่งค้างอยู่จะได้เปิดคอนเทนเนอร์ใหม่ไม่ได้
        remove_all(self._label)
