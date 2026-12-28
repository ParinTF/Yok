"""ห้องตรวจของงานหนึ่งงาน ทุกคอนเทนเนอร์ที่เปิดจากที่นี่เริ่มจาก repo ชุดเดียวกัน"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

from .sandbox import Pipe, Sandbox, SandboxError, Snapshot, open_gate, remove_all

STEP_TIMEOUT = 120
TEST_TIMEOUT = 600

APPLY_PATCH = "/opt/yok/apply_patch.py"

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
    """ใช้กับ with ออกจากบล็อกแล้วคอนเทนเนอร์ทุกตัวของงานถูกลบ"""

    def __init__(
        self,
        files: Snapshot,
        image: str,
        *,
        network: bool = False,
        allowed: Sequence[str] = (),
        extras: Mapping[str, bytes] | None = None,
        pipes: Sequence[Pipe] = (),
        step_timeout: int = STEP_TIMEOUT,
    ) -> None:
        self.network = network
        self.allowed = tuple(allowed)  # ที่อยู่ในเน็ตที่ไปได้ แม้ network จะปิดอยู่
        self.step_timeout = step_timeout
        self._files = files
        self._image = image
        self._extras = {  # ไฟล์นอก repo ที่ทุกคอนเทนเนอร์ต้องมี
            APPLY_PATCH: (Path(__file__).parent / "apply_patch.py").read_bytes(),
            "/usr/local/bin/apply_patch": f'#!/bin/sh\nexec python3 {APPLY_PATCH} "$@"\n'.encode(),
            **(extras or {}),
        }
        self._label = f"yok={uuid4().hex}"
        self._pipes = list(pipes)
        if allowed:
            self._pipes.append(open_gate(image, self.allowed, self._label))
        self._closed = False

    def box(
        self, *patches: bytes, extras: Mapping[str, bytes] | None = None, network: bool = False
    ) -> Sandbox:
        """คอนเทนเนอร์ใหม่ที่ใส่ patches ไว้แล้ว ใช้กับ with"""
        if self._closed:
            raise SandboxError("งานนี้ปิดไปแล้ว")
        return Sandbox(
            self._files,
            self._image,
            patches=patches,
            extras={**self._extras, **(extras or {})},
            label=self._label,
            network=self.network or network,
            pipes=self._pipes,
            timeout=self.step_timeout,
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

    def __enter__(self) -> Lab:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def close(self) -> None:
        self._closed = True  # ตัวที่ยังวิ่งค้างอยู่จะได้เปิดคอนเทนเนอร์ใหม่ไม่ได้
        remove_all(self._label)
