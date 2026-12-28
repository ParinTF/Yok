"""คอนเทนเนอร์ที่โมเดลใช้ทำงาน ได้แค่สำเนาของ repo ไฟล์จริงบนเครื่องไม่ถูกแตะ"""

from __future__ import annotations

import hashlib
import io
import subprocess
import tarfile
import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from fnmatch import fnmatch
from functools import cached_property
from pathlib import Path

from . import gate
from .loop import CommandResult

IMAGES = Path(__file__).parent / "images"

SKIP_DIRS = {".venv", "venv", "node_modules", "__pycache__", ".vs", ".next", ".turbo"}
SECRETS = (".env", ".env.*", "*.pem", "*.key", "*.pfx")
NOT_SECRET = {".env.example", ".env.sample", ".env.template"}

# จดว่าไฟล์ไหนขึ้นบรรทัดแบบ Windows (CRLF) ทั้งไฟล์
NOTE_CRLF = "{ git ls-files --eol -z | grep -z '^i/crlf ' | cut -z -f 2- || true; } > .git/yok-crlf"

# ทำก่อนดูว่าแก้อะไรไป
# AI มักเขียนไฟล์ใหม่ทั้งไฟล์ด้วย LF ถ้าของเดิมเป็น CRLF ทุกบรรทัดจะดูเหมือนถูกแก้
# จึงเปลี่ยนกลับให้ โดยไม่ไปเติมอะไรให้บรรทัดสุดท้ายที่ไม่มีขึ้นบรรทัด
# ส่วนโฟลเดอร์ที่มันสั่ง dotnet publish ไว้ไม่ใช่สิ่งที่แก้ ดูออกจากไฟล์ที่ .NET ทำให้ทุกครั้ง
TIDY = r"""
git ls-files -z --others --exclude-standard -- '*.deps.json' | while IFS= read -r -d '' file; do
  printf '/%s/\n' "$(dirname -- "$file")" >> .git/info/exclude
done
git diff --name-only -z --diff-filter=M yok-base | while IFS= read -r -d '' file; do
  grep -qzxF -- "$file" .git/yok-crlf || continue
  grep -qv $'\r$' "$file" || continue
  if [ -z "$(tail -c 1 "$file")" ]; then lines=; else lines='$!'; fi
  sed -i "${lines}s/\r*\$/\r/" "$file"
done
"""

# ทุกคอนเทนเนอร์เริ่มด้วย commit เดียวกัน patch ที่ได้จึงเอาไปใส่ในสำเนาสะอาดได้พอดี
# รายชื่อไฟล์ของ repo มาทาง stdin และถูกเก็บทั้งหมดแม้ .gitignore จะบอกให้ข้าม
# ส่วนของที่ build แล้วเกิดขึ้น เช่น obj/ ไม่ถูกเก็บ จะได้ไม่โผล่ใน patch
# ใช้เฉพาะคำสั่งที่ git 2.25 รู้จัก เพราะ image ของ .NET รุ่นเก่ามีแค่นั้น
SETUP = rf"""
set -e
git init -q
git symbolic-ref HEAD refs/heads/main
git config user.name yok
git config user.email yok@localhost
git config core.autocrlf false
printf '%s\n' __pycache__/ '*.pyc' .pytest_cache/ '*.egg-info/' bin/ obj/ TestResults/ \
  node_modules/ .next/ .turbo/ coverage/ >> .git/info/exclude
xargs -0 --no-run-if-empty git --literal-pathspecs add -f --
git add -A
git commit -q --allow-empty -m base
git tag yok-base
{NOTE_CRLF}
"""

# ถือว่าทุกอย่างที่มีตอนนี้เป็นจุดเริ่มต้นใหม่ diff ต่อจากนี้จะเห็นเฉพาะสิ่งที่เพิ่งเปลี่ยน
REBASE = f"""
set -e
git add -A
git commit -q --allow-empty -m setup
git tag -f yok-base > /dev/null
{NOTE_CRLF}
"""

# commit แรกคือ repo ที่ยังไม่มีใครแก้อะไร
RESTORE = r"""
set -e
first=$(git rev-list --max-parents=0 yok-base)
while IFS= read -r -d '' file || [ -n "$file" ]; do
  rm -rf -- "$file"
  git ls-tree -z "$first" -- "$file" | grep -qz . || continue
  git --literal-pathspecs checkout -q "$first" -- "$file"
done
git add -A
"""

# เอาไฟล์ของ repo ออก เหลือแค่ของที่ติดตั้งหรือ build เพิ่ม เช่น node_modules กับ obj
STRIP = "git ls-files -z | xargs -0 --no-run-if-empty rm -f && rm -rf .git"

# เก็บผลลงไฟล์ก่อนแล้วค่อยตัดให้สั้น ผลยาวเป็นล้านบรรทัดจะได้ไม่ท่วมบทสนทนา
# และโปรเซสที่โมเดลเปิดค้างไว้เบื้องหลังจะได้ไม่ทำให้เราค้างตาม
RUNNER = r"""
cat > /tmp/yok.sh
ulimit -f 1048576
timeout -k 5 "$1" bash /tmp/yok.sh > /tmp/yok.out 2>&1 < /dev/null
code=$?
size=$(wc -c < /tmp/yok.out)
if [ "$size" -le 10000 ]; then
  cat /tmp/yok.out
else
  head -c 4000 /tmp/yok.out
  printf '\n... [%s bytes cut] ...\n' "$((size - 10000))"
  tail -c 6000 /tmp/yok.out
fi
printf '\n<yok-exit>%s' "$code"
"""
EXIT_MARK = b"\n<yok-exit>"

# เป็น bytes ตลอดทาง เพราะถ้าแปลงเป็นข้อความ ไฟล์ที่ขึ้นบรรทัดแบบ Windows (CRLF) จะเพี้ยน
DIFF = ("git", "-c", "core.quotepath=off", "diff", "--cached")
DIFF += ("--no-color", "--no-ext-diff", "--no-textconv", "--no-renames")

# ถ้าโปรแกรมเราตายกลางทาง คอนเทนเนอร์จะปิดตัวเองใน 1 วัน งานเดียวอาจนานหลายชั่วโมงถ้าโมเดลรันบน CPU
LIFETIME = "86400"

DOCKER_OFFLINE = (
    "failed to connect to the docker api",
    "cannot connect to the docker daemon",
    "error during connect",
)


class SandboxError(RuntimeError):
    """Docker หรือ git ในคอนเทนเนอร์ทำงานไม่สำเร็จ"""


@dataclass(frozen=True)
class Snapshot:
    """สำเนาของ repo ณ ตอนเริ่มงาน"""

    tar: bytes
    names: tuple[str, ...]  # เฉพาะไฟล์ ไม่รวมโฟลเดอร์

    def replace(self, files: Mapping[str, bytes]) -> Snapshot:
        """สำเนาเดียวกันแต่บางไฟล์มีเนื้อหาใหม่ tar ใช้ตัวที่มาทีหลังเสมอ จึงแค่ต่อท้ายพอ"""
        buffer = io.BytesIO(self.tar)
        with tarfile.open(fileobj=buffer, mode="a") as tar:
            _add(tar, files, 0o644)
        return Snapshot(buffer.getvalue(), self.names)

    @cached_property
    def _places(self) -> dict[str, slice]:
        """แต่ละไฟล์อยู่ตรงไหนของ tar จะได้ไม่ต้องไล่หาใหม่ทุกครั้ง"""
        with tarfile.open(fileobj=io.BytesIO(self.tar)) as tar:
            return {
                file.name: slice(file.offset_data, file.offset_data + file.size)
                for file in tar
                if file.isfile()
            }

    def read(self, name: str) -> str:
        """เนื้อหาของไฟล์ไว้อ่าน บรรทัดที่จบแบบ Windows จบแบบเดียวกันหมด ว่างถ้าไม่มีไฟล์นี้"""
        text = self.tar[self._places.get(name, slice(0))].decode(errors="replace")
        return text.replace("\r\n", "\n")


def snapshot(repo: Path, skip: Path | None = None) -> Snapshot:
    """แพ็ก repo เป็น tar ก้อนเดียว เว้น .git ของที่สร้างใหม่ได้ และไฟล์ที่น่าจะเก็บความลับ"""
    names: list[str] = []

    def keep(info: tarfile.TarInfo) -> tarfile.TarInfo | None:
        name = info.name.rsplit("/", 1)[-1]
        if name == ".git" or (info.isdir() and name in SKIP_DIRS):
            return None
        if info.isdir() and name in ("bin", "obj") and _builds_dotnet(repo / info.name):
            return None
        if name not in NOT_SECRET and any(fnmatch(name, pattern) for pattern in SECRETS):
            return None
        if skip and repo / info.name == skip:
            return None
        info.uid = info.gid = 0
        info.uname = info.gname = ""
        if not info.isdir():
            names.append(info.name)
        return info

    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w") as tar:
        for child in sorted(repo.iterdir()):
            tar.add(child, arcname=child.name, filter=keep)
    return Snapshot(buffer.getvalue(), tuple(names))


def _add(tar: tarfile.TarFile, files: Mapping[str, bytes], mode: int) -> None:
    for path, data in files.items():
        info = tarfile.TarInfo(path.lstrip("/"))
        info.size, info.mode = len(data), mode
        tar.addfile(info, io.BytesIO(data))


def _builds_dotnet(folder: Path) -> bool:
    """bin กับ obj ที่อยู่ข้างไฟล์ .csproj คือของที่ build บนเครื่องเรา เอาเข้าไปแล้วจะพัง"""
    return any(folder.parent.glob("*.*proj"))


def remove_all(label: str) -> None:
    """ลบคอนเทนเนอร์กับวงเน็ตที่ติดป้ายนี้ ใช้เก็บกวาดตอนจบงานหรือตอนกด Ctrl+C"""
    for find, remove in (
        (["ps", "--all"], ["rm", "--force", "--volumes"]),
        (["network", "ls"], ["network", "rm"]),
    ):
        command = ["docker", *find, "--quiet", "--filter", f"label={label}"]
        if ids := subprocess.run(command, capture_output=True).stdout.decode().split():
            subprocess.run(["docker", *remove, *ids], capture_output=True)


def ensure_image(kind: str = "python", tag: str = "") -> str:
    """build image ของเราเองจาก images/<kind>.Dockerfile ถ้ายังไม่มี แล้วคืนชื่อ"""
    recipe = (IMAGES / f"{kind}.Dockerfile").read_bytes()
    name = f"yok-{kind}:{f'{tag}-' if tag else ''}{hashlib.sha256(recipe).hexdigest()[:12]}"
    if not has_image(name):
        options = ["--build-arg", f"TAG={tag}"] if tag else []
        _show(["docker", "build", "--tag", name, *options, "-"], recipe)
    return name


def fetch_image(name: str) -> str:
    """โหลด image ที่คนระบุมาเอง ถ้ายังไม่มีในเครื่อง"""
    if not has_image(name):
        _show(["docker", "pull", name])
    return name


def has_image(name: str) -> bool:
    try:
        _docker("image", "inspect", name)
    except SandboxError as error:
        if "no such image" not in str(error).lower():
            raise
        return False
    return True


def _show(command: list[str], stdin: bytes | None = None) -> None:
    """ปล่อยให้ Docker พิมพ์ความคืบหน้าเอง เพราะรอบแรกต้องโหลดนาน"""
    for pause in (3, 10, 0):  # ที่โหลด image ล่มชั่วคราวได้
        if not subprocess.run(command, input=stdin).returncode:
            return
        time.sleep(pause)
    raise SandboxError(f"เตรียม image ไม่สำเร็จ: {' '.join(command)}")


@dataclass(frozen=True)
class Pipe:
    """ทางออกหนึ่งทางของคอนเทนเนอร์ที่ไม่มีเน็ต ต่อไปที่พอร์ตนี้ข้างในแล้วจะไปโผล่ที่อีกคอนเทนเนอร์"""

    holder: str  # คอนเทนเนอร์ที่ถือปลายท่ออีกฝั่ง
    folder: str
    port: int
    settings: tuple[tuple[str, str], ...] = ()  # ค่าที่บอกโปรแกรมข้างในว่าให้มาทางนี้

    @property
    def path(self) -> str:
        return f"{self.folder}/pipe"


def open_pipe(
    image: str,
    label: str,
    network: str,
    pipe: Pipe,
    side: str,
    *allowed: str,
) -> Pipe:
    """เปิดคอนเทนเนอร์ที่ถือปลายท่อ network คือที่ที่มันไปถึงได้"""
    options = ["--label", label, "--cap-drop", "ALL", "--security-opt", "no-new-privileges"]
    options += ["--user", "root", "--network", network, "--volume", pipe.folder]
    serve = ["python3", "-c", _gate_code(), side, pipe.path, *allowed]
    started = _docker(
        "run", "--detach", "--rm", "--init", *options, "--entrypoint", "timeout", image, LIFETIME,
        *serve,
    )  # fmt: skip
    return replace(pipe, holder=started.decode().strip())


def open_gate(image: str, allowed: Sequence[str], label: str) -> Pipe:
    """ช่องออกเน็ตที่ไปได้เฉพาะที่อยู่ใน allowed"""
    port = 3128
    settings = (("HTTPS_PROXY", f"http://127.0.0.1:{port}"),)
    pipe = Pipe("", "/run/yok-web", port, settings)
    return open_pipe(image, label, "bridge", pipe, "web", *allowed)


def _gate_code() -> str:
    return Path(gate.__file__).read_text(encoding="utf-8")


class Sandbox:
    """คอนเทนเนอร์หนึ่งตัวที่มีสำเนาของ repo อยู่ที่ /work และใส่ patches ไว้ให้แล้ว"""

    def __init__(
        self,
        files: Snapshot,
        image: str,
        *,
        patches: Sequence[bytes] = (),
        extras: Mapping[str, bytes] | None = None,
        label: str = "yok",
        network: bool = False,
        pipes: Sequence[Pipe] = (),
        memory: str = "4g",
        timeout: int = 120,
    ) -> None:
        self._files = files
        self._image = image
        self._patches = [patch for patch in patches if patch]
        self._extras = extras or {}
        self._pipes = pipes
        self._timeout = timeout
        self._label = label
        self._id = ""
        self._options = [
            "--label", label,
            "--network", "bridge" if network else "none",
            "--cap-drop", "ALL",
            "--security-opt", "no-new-privileges",
            "--pids-limit", "1024",
            "--memory", memory,
            "--workdir", "/work",
            # บางโปรแกรมถามหาที่อยู่ของเครื่องตัวเองตอนเปิด ถ้าไม่มีเน็ตจะหาไม่เจอแล้วพัง
            "--hostname", "yok", "--add-host", "yok:127.0.0.1",
            "--env", "LANG=C.UTF-8",
            "--env", "PYTHONDONTWRITEBYTECODE=1",
            "--env", "PAGER=cat",
            "--env", "GIT_PAGER=cat",
            "--env", "NO_COLOR=1",
        ]  # fmt: skip
        for pipe in pipes:
            self._options += ["--volumes-from", f"{pipe.holder}:ro"]
            for name, value in pipe.settings:
                self._options += ["--env", f"{name}={value}"]

    def __enter__(self) -> Sandbox:
        start = ["run", "--detach", "--rm", "--init", *self._options, "--entrypoint", "sleep"]
        self._id = _docker(*start, self._image, LIFETIME).decode().strip()
        try:
            for pipe in self._pipes:
                forward = ["python3", "-c", _gate_code(), "in", str(pipe.port), pipe.path]
                _docker("exec", "--detach", "--user", "root", self._id, *forward)
            self._exec("tar", "--no-same-owner", "-xf", "-", stdin=self._files.tar)
            self.put(self._extras)
            names = "\0".join(self._files.names).encode(errors="surrogateescape")
            self._exec("bash", "-c", SETUP, stdin=names)
            for patch in self._patches:
                self.apply(patch)
            if self._patches:
                self._exec("bash", "-c", REBASE)
        except BaseException:
            self.close()
            raise
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def unplug(self) -> None:
        """ตัดเน็ตของคอนเทนเนอร์ที่เปิดมาแบบมีเน็ต"""
        if self._pipes:
            # .NET Core 3.1 ต่อไป 127.0.0.1 ไม่ได้ถ้าไม่มีการ์ดเน็ตเลย จึงให้อยู่ในวงปิดที่มีมันตัวเดียว
            own = ["--internal", "--label", self._label, f"yok-{self._id[:12]}"]
            network = _docker("network", "create", *own).decode().strip()
            _docker("network", "connect", network, self._id)
        _docker("network", "disconnect", "bridge", self._id)

    def close(self) -> None:
        if self._id:
            subprocess.run(["docker", "rm", "--force", self._id], capture_output=True)
            self._id = ""

    def run(self, script: str, timeout: int | None = None) -> CommandResult:
        """รันคำสั่ง bash หนึ่งชุด คำสั่งที่ล้มไม่ใช่ error ของเรา แค่ส่งผลกลับให้โมเดลอ่าน"""
        limit = timeout or self._timeout
        started = time.monotonic()
        done = _call(
            ["docker", "exec", "-i", self._id, "bash", "-c", RUNNER, "yok", str(limit)],
            stdin=script.encode(),
            timeout=limit + 60,
        )
        output, mark, code = done.stdout.rpartition(EXIT_MARK)
        if not mark:  # ไปไม่ถึงบรรทัดสุดท้ายของ RUNNER แปลว่าพังที่ Docker ไม่ใช่ที่คำสั่งของโมเดล
            raise SandboxError(_message(done))
        text = output.decode(errors="replace").strip("\n")
        if int(code) == 124:
            text += f"\n[stopped: still running after {limit} seconds]"
        elif int(code) == 137:
            text += "\n[killed: ran too long or used too much memory]"
        return CommandResult(int(code), text, round(time.monotonic() - started, 2))

    def diff(self, exclude: Sequence[str] = (), only: Sequence[str] = ()) -> bytes:
        """สิ่งที่โมเดลเปลี่ยนไปทั้งหมดเทียบกับตอนเริ่ม ถึงมันจะ commit เองก็ยังเห็น"""
        paths = [f":(literal){path}" for path in only] or ["."]
        return self._changes("--binary", paths=[*paths, *_except(exclude)])

    def lines(self, exclude: Sequence[str] = ()) -> int:
        """จำนวนบรรทัดที่เพิ่มรวมกับที่ลบ"""
        rows = self._changes("--numstat", paths=[".", *_except(exclude)]).splitlines()
        counts = [count for row in rows for count in row.split(b"\t")[:2]]
        return sum(int(count) if count.isdigit() else 1 for count in counts)

    def changed(self, paths: Sequence[str] = (".",), *options: str) -> tuple[str, ...]:
        """รายชื่อไฟล์ใต้ paths ที่ถูกเพิ่ม แก้ หรือลบ"""
        if not paths:
            return ()
        names = self._changes("--name-only", "-z", *options, paths=paths)
        return tuple(name for name in names.decode(errors="replace").split("\0") if name)

    def edited(self) -> tuple[str, ...]:
        """เฉพาะไฟล์ที่มีอยู่ก่อนแล้วและถูกแก้หรือลบ ไม่นับไฟล์ใหม่"""
        return self.changed((".",), "--diff-filter=a")

    def apply(self, patch: bytes) -> None:
        self._exec("git", "apply", "--index", "--whitespace=nowarn", "-", stdin=patch)

    def restore(self, names: Sequence[str]) -> None:
        """ให้ไฟล์พวกนี้กลับไปเหมือนใน repo ก่อนใส่ patch อะไร ที่ไม่เคยมีก็ลบออก"""
        self._exec("bash", "-c", RESTORE, stdin="\0".join(names).encode(errors="surrogateescape"))

    def put(self, files: Mapping[str, bytes]) -> None:
        """วางไฟล์ตามที่อยู่เต็มในชื่อของ root โมเดลอ่านและรันได้ แต่แก้ไม่ได้"""
        if not files:
            return
        buffer = io.BytesIO()
        with tarfile.open(fileobj=buffer, mode="w") as tar:
            _add(tar, files, 0o755)
        # umask ของแต่ละเครื่องไม่เหมือนกัน ถ้าไม่กำหนดเอง โฟลเดอร์ที่สร้างใหม่อาจเปิดให้ใครเขียนก็ได้
        unpack = ["bash", "-c", "umask 022 && tar --no-same-owner -C / -xf -"]
        _docker("exec", "-i", "--user", "root", self._id, *unpack, stdin=buffer.getvalue())

    def read(self, path: str) -> bytes:
        return self._exec("cat", path)

    def save(self, name: str) -> None:
        """เก็บเครื่องที่ลงของเสร็จแล้วเป็น image ใหม่ โดยไม่มีไฟล์ของ repo ติดไปด้วย"""
        self._exec("bash", "-c", STRIP)
        _docker("commit", "--change", "LABEL yok=", self._id, name)

    def _changes(self, *options: str, paths: Sequence[str]) -> bytes:
        self._exec("bash", "-c", TIDY)
        self._exec("git", "add", "-A")
        return self._exec(*DIFF, *options, "yok-base", "--", *paths)

    def _exec(self, *command: str, stdin: bytes | None = None) -> bytes:
        return _docker("exec", "-i", self._id, *command, stdin=stdin)


def _except(paths: Sequence[str]) -> list[str]:
    return [f":(exclude,literal){path}" for path in paths]


def _docker(*args: str, stdin: bytes | None = None) -> bytes:
    done = _call(["docker", *args], stdin=stdin)
    if done.returncode:
        raise SandboxError(_message(done))
    return done.stdout


def docker(*args: str, stdin: bytes | None = None) -> str:
    """สั่ง docker ตรงๆ แล้วคืนข้อความที่มันตอบ ใช้กับคอนเทนเนอร์ที่ไม่ใช่ Sandbox"""
    return _docker(*args, stdin=stdin).decode(errors="replace").strip()


def _call(
    command: list[str], stdin: bytes | None = None, timeout: int = 600
) -> subprocess.CompletedProcess[bytes]:
    try:
        return subprocess.run(command, input=stdin or b"", capture_output=True, timeout=timeout)
    except FileNotFoundError:
        raise SandboxError("ไม่พบคำสั่ง docker ติดตั้ง Docker Desktop ก่อน") from None
    except subprocess.TimeoutExpired:
        raise SandboxError("Docker ไม่ตอบ ลองเปิด Docker Desktop ใหม่") from None


def _message(done: subprocess.CompletedProcess[bytes]) -> str:
    text = done.stderr.decode(errors="replace").strip()
    if any(phrase in text.lower() for phrase in DOCKER_OFFLINE):
        return "ต่อ Docker ไม่ได้ เปิด Docker Desktop แล้วลองใหม่"
    return text or f"Docker จบด้วยรหัส {done.returncode}"
