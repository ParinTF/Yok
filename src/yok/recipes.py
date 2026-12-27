"""ดูจากไฟล์ใน repo ว่าต้องใช้เครื่องแบบไหน และต้องลงอะไรก่อนถึงจะรันเทสต์ได้"""

from __future__ import annotations

import shlex
import tomllib
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

# ชื่อกลุ่ม library สำหรับเทสต์ที่ repo ของ Python นิยมใช้
TEST_GROUPS = {"test", "tests", "testing", "dev", "develop", "development"}

DOTNET_INPUTS = ("*.*proj", "*.props", "*.targets", "global.json", "packages.lock.json")
IGNORED = {"bin", "obj", "node_modules", ".git", ".venv", "venv"}


@dataclass(frozen=True)
class Recipe:
    kind: str = "python"  # ชื่อ Dockerfile ใน images/
    setup: str = ""  # คำสั่งที่รันครั้งเดียวตอนต่อเน็ตได้ ว่างคือไม่ต้องลงอะไร
    inputs: tuple[Path, ...] = ()  # ไฟล์ที่กำหนดว่าต้องลงอะไร ถ้าเปลี่ยนต้องเตรียมเครื่องใหม่


def detect(repo: Path) -> Recipe:
    return _dotnet(repo) or _python(repo) or Recipe()


def _dotnet(repo: Path) -> Recipe | None:
    projects = sorted(find(repo, "*.*proj"))
    if not projects:
        return None
    # ถ้ามี solution ที่รวมทุกโปรเจคไว้แล้วก็สั่งที่เดียวพอ
    targets = sorted([*repo.glob("*.sln"), *repo.glob("*.slnx")])[:1] or projects
    names = [shlex.quote(target.relative_to(repo).as_posix()) for target in targets]
    inputs = [path for pattern in DOTNET_INPUTS for path in find(repo, pattern)]
    inputs += [path for path in repo.iterdir() if path.name.lower() == "nuget.config"]
    setup = " && ".join(f"dotnet restore {name}" for name in names)
    return Recipe("dotnet", setup, tuple(sorted({*inputs, *targets})))


def _python(repo: Path) -> Recipe | None:
    wanted: list[str] = []
    inputs: list[Path] = []

    for path in sorted([*repo.glob("*requirements*.txt"), *repo.glob("requirements/*.txt")]):
        words = set(path.stem.replace("_", "-").split("-"))
        if path.name == "requirements.txt" or words & TEST_GROUPS:
            wanted += ["-r", path.relative_to(repo).as_posix()]
            inputs.append(path)

    settings = _toml(repo / "pyproject.toml")
    project = settings.get("project", {})
    optional = project.get("optional-dependencies", {})
    extras = sorted(TEST_GROUPS & optional.keys())
    if "build-system" in settings or (repo / "setup.py").exists():
        wanted += ["-e", f".[{','.join(extras)}]" if extras else "."]
    else:
        # แอปที่ไม่ได้ทำไว้ให้ติดตั้ง เช่นที่ uv init สร้าง ลงแค่ของที่มันใช้
        wanted += [
            *project.get("dependencies", []),
            *(item for name in extras for item in optional[name]),
        ]
    for group in sorted(TEST_GROUPS & settings.get("dependency-groups", {}).keys()):
        wanted += ["--group", group]

    if not wanted:
        return None
    inputs += [
        path
        for name in ("pyproject.toml", "setup.py", "setup.cfg")
        if (path := repo / name).exists()
    ]
    # หลาย repo อ่านเลขเวอร์ชันจาก git tag ซึ่งในคอนเทนเนอร์ไม่มี จึงบอกเลขสมมติไปแทน
    version = "SETUPTOOLS_SCM_PRETEND_VERSION=0.0.0"
    return Recipe("python", f"{version} pip install {shlex.join(wanted)}", tuple(inputs))


def find(repo: Path, pattern: str) -> Iterator[Path]:
    """ไฟล์ใน repo ที่ชื่อตรงกับ pattern เว้นโฟลเดอร์ของที่สร้างใหม่ได้"""
    for path in repo.rglob(pattern):
        if not IGNORED & set(path.relative_to(repo).parts):
            yield path


def _toml(path: Path) -> dict[str, Any]:
    try:
        return tomllib.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, tomllib.TOMLDecodeError):
        return {}
