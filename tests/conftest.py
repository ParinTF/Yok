import os
import shutil
from types import SimpleNamespace

import pytest

from yok import demo
from yok.agents import Bench
from yok.lab import Lab
from yok.loop import Meter
from yok.sandbox import SandboxError, ensure_image, snapshot


@pytest.fixture(scope="session")
def image():
    """image ของ sandbox เครื่องที่ไม่มี Docker จะข้ามเทสต์กลุ่มนี้ไป แต่บน CI ต้องมีเสมอ"""
    try:
        return ensure_image()
    except SandboxError as error:
        if os.environ.get("CI"):
            raise
        pytest.skip(str(error))


@pytest.fixture
def shop(tmp_path):
    return shutil.copytree(demo.REPO, tmp_path / "outer" / "shop-repo")


@pytest.fixture
def bench(shop, image):
    """ของที่ทุกบทบาทต้องใช้ พร้อมสมุดจดเหตุการณ์"""
    events = []

    def record(actor, kind, data):
        events.append(SimpleNamespace(actor=actor, kind=kind, **data))

    lab = Lab(snapshot(shop), image)
    yield SimpleNamespace(
        bench=Bench(lab, Meter(10**9), record, demo.BUG, protect=("tests",)), events=events, lab=lab
    )
    lab.close()
