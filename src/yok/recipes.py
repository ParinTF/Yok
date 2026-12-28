"""ดูจากไฟล์ใน repo ว่าต้องใช้เครื่องแบบไหน และต้องลงอะไรก่อนถึงจะรันเทสต์ได้"""

from __future__ import annotations

import fnmatch
import json
import os
import shlex
import tomllib
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

# ชื่อกลุ่ม library สำหรับเทสต์ที่ repo ของ Python นิยมใช้
TEST_GROUPS = {"test", "tests", "testing", "dev", "develop", "development"}

DOTNET_INPUTS = ("*.*proj", "*.props", "*.targets", "global.json", "packages.lock.json")
IGNORED = {"bin", "obj", "node_modules", "vendor", ".git", ".venv", "venv"}

# ไฟล์ที่บอกว่าใช้ตัวไหนลง package และคำสั่งที่ลงตามนั้นเป๊ะๆ
LOCKS = {
    "package-lock.json": "npm ci",
    "pnpm-lock.yaml": "pnpm install --frozen-lockfile",
    "yarn.lock": "yarn install --immutable",
}
SOURCES = {
    "go": ("*.go",),
    "node": ("*.ts", "*.tsx", "*.js", "*.jsx", "*.mjs", "*.vue", "*.svelte"),
    "python": ("*.py",),
}


@dataclass(frozen=True)
class Recipe:
    kind: str = "python"  # ชื่อ Dockerfile ใน images/
    setup: str = ""  # คำสั่งที่รันครั้งเดียวตอนต่อเน็ตได้ ว่างคือไม่ต้องลงอะไร
    inputs: tuple[Path, ...] = ()  # ไฟล์ที่กำหนดว่าต้องลงอะไร ถ้าเปลี่ยนต้องเตรียมเครื่องใหม่


def detect(repo: Path) -> Recipe:
    if recipe := _dotnet(repo):
        return recipe
    amount = {
        kind: sum(".min." not in path.name for pattern in names for path in find(repo, pattern))
        for kind, names in SOURCES.items()
    }
    found = {"python": _python(repo) or Recipe(), "go": _go(repo), "node": _node(repo)}
    if amount["node"] and not amount["python"]:  # สคริปต์ JavaScript เปล่าๆ ไม่มี package.json
        found["node"] = found["node"] or Recipe("node")
    # repo ที่มีหลายภาษา ดูว่าเขียนด้วยภาษาไหนเยอะสุด
    return found[max((kind for kind, recipe in found.items() if recipe), key=amount.get)]


def _go(repo: Path) -> Recipe | None:
    modules = sorted(find(repo, "go.mod"))
    if not modules:
        return None
    # รันเทสต์เปล่าๆ ไว้ก่อนหนึ่งรอบ ของที่ต้อง build นานๆ จะได้เสร็จตั้งแต่ตอนนี้
    warm = "go mod download && (go test -run '^$' ./... > /dev/null 2>&1 || true)"
    inputs = [path for pattern in ("go.mod", "go.sum", "go.work") for path in find(repo, pattern)]
    web = _node(repo)  # หน้าเว็บที่อยู่ใน repo เดียวกัน
    return Recipe(
        "go",
        " && ".join([_inside(repo, modules, warm), *([web.setup] if web else [])]),
        tuple(sorted({*inputs, *(web.inputs if web else ())})),
    )


def _node(repo: Path) -> Recipe | None:
    packages = sorted(find(repo, "package.json"))
    if not packages:
        return None
    locks = [path for name in LOCKS for path in sorted(find(repo, name))]
    if locks:
        steps = [_inside(repo, [lock], LOCKS[lock.name]) for lock in locks]
    else:
        steps = [
            _inside(repo, [path], f"{manager} install")
            for path in packages
            if (manager := _by(path))
        ]
    inputs = [
        path
        for name in ("package.json", ".npmrc", ".yarnrc.yml", "pnpm-workspace.yaml", *LOCKS)
        for path in find(repo, name)
    ]
    setup = " && ".join(filter(None, steps))
    return Recipe("node", setup, tuple(sorted(inputs)))


def _by(package: Path) -> str:
    """ของที่ package.json นี้ต้องใช้ ลงด้วยโปรแกรมไหน ว่างคือไม่ต้องลงอะไร"""
    try:
        wanted = json.loads(package.read_text(encoding="utf-8"))
    except ValueError:
        return ""
    chosen = str(wanted.get("packageManager", "")).partition("@")[0]
    if chosen in ("pnpm", "yarn"):  # ถึงไม่มีอะไรให้ลง ตัวมันเองก็ต้องโหลดไว้ก่อน
        return chosen
    parts = ("dependencies", "devDependencies", "workspaces")
    return "npm" if any(wanted.get(name) for name in parts) else ""


def _inside(repo: Path, files: Iterable[Path], command: str) -> str:
    """คำสั่งที่รันในโฟลเดอร์ของแต่ละไฟล์"""
    places = [file.parent.relative_to(repo).as_posix() for file in files]
    return " && ".join(
        command if place == "." else f"(cd {shlex.quote(place)} && {command})" for place in places
    )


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
    for folder, inner, names in os.walk(repo):
        inner[:] = [name for name in inner if name not in IGNORED]
        for name in fnmatch.filter(names, pattern):
            yield Path(folder, name)


def _toml(path: Path) -> dict[str, Any]:
    try:
        return tomllib.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, tomllib.TOMLDecodeError):
        return {}
