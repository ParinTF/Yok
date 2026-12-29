"""ดูให้ออกว่า repo ต้องลงอะไร และของที่ลงต้องยังอยู่ครบตอนไม่มีเน็ต"""

import json
import os
import shutil
import subprocess
from pathlib import Path
from uuid import uuid4

import pytest

from yok import demo
from yok.agents import Proof
from yok.bugs import BugJob, run
from yok.lab import Lab
from yok.models import Scripted
from yok.prepare import prepare
from yok.recipes import Recipe, detect
from yok.sandbox import SandboxError, snapshot

PIP = "SETUPTOOLS_SCM_PRETEND_VERSION=0.0.0 pip install "


@pytest.fixture
def make(tmp_path):
    """สร้าง repo จากชื่อไฟล์กับเนื้อหา"""

    def build(**files):
        for name, text in files.items():
            path = tmp_path / name.replace("__", "/")
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        return tmp_path

    return build


def inputs(repo):
    return [path.relative_to(repo).as_posix() for path in detect(repo).inputs]


def test_plain_scripts_need_nothing(make):
    assert detect(make(**{"app.py": "", "README.md": ""})) == Recipe()


def test_picks_requirements_that_tests_need(make):
    names = ["requirements.txt", "requirements-dev.txt", "requirements-mypy.txt"]
    repo = make(**dict.fromkeys([*names, "requirements__test.txt", "docs__requirements.txt"], "x"))
    assert detect(repo).setup == (
        f"{PIP}-r requirements/test.txt -r requirements-dev.txt -r requirements.txt"
    )


def test_installs_the_project_with_its_test_extras(make):
    text = """
[project]
name = "x"
optional-dependencies.tests = ["freezegun"]
optional-dependencies.docs = ["mkdocs"]
[dependency-groups]
dev = ["pytest"]
[build-system]
requires = ["hatchling"]
"""
    repo = make(**{"pyproject.toml": text})
    assert detect(repo).setup == f"{PIP}-e '.[tests]' --group dev"
    assert inputs(repo) == ["pyproject.toml"]


def test_app_that_is_not_a_package_gets_only_what_it_uses(make):
    text = """
[project]
name = "x"
dependencies = ["httpx>=0.27", "rich"]
optional-dependencies.dev = ["respx"]
"""
    repo = make(**{"pyproject.toml": text})
    assert detect(repo).setup == f"{PIP}'httpx>=0.27' rich respx"


def test_settings_only_pyproject_is_not_a_project(make):
    assert detect(make(**{"pyproject.toml": "[tool.ruff]\nline-length = 90"})) == Recipe()
    assert detect(make(**{"pyproject.toml": "not toml ["})) == Recipe()


def test_dotnet_restores_the_solution_or_every_project(make):
    repo = make(**{"Shop__Shop.csproj": "", "My Tests__T.csproj": "", "Shop__obj__old.csproj": ""})
    assert detect(repo).kind == "dotnet"
    assert (
        detect(repo).setup
        == "dotnet restore 'My Tests/T.csproj' && dotnet restore Shop/Shop.csproj"
    )
    make(**{"Shop.sln": "", "NuGet.Config": "", "requirements.txt": ""})
    assert detect(repo).setup == "dotnet restore Shop.sln"
    assert sorted(inputs(repo)) == sorted(
        ["My Tests/T.csproj", "NuGet.Config", "Shop.sln", "Shop/Shop.csproj"]
    )


WARM = "go mod download && (go test -run '^$' ./... > /dev/null 2>&1 || true)"


def test_node_installs_exactly_what_the_lock_file_says(make):
    repo = make(**{"package.json": '{"scripts": {"test": "node --test"}}', "app.ts": ""})
    assert detect(repo) == Recipe("node", "", (repo / "package.json",))  # ไม่ต้องลงอะไร
    make(**{"package.json": '{"packageManager": "pnpm@10.9.0"}'})
    assert detect(repo).setup == "pnpm install"
    make(**{"package.json": '{"devDependencies": {"vitest": "4"}}'})
    assert detect(repo).setup == "npm install"
    make(**{"package-lock.json": "{}", "node_modules__x__package.json": '{"dependencies": {}}'})
    assert detect(repo).setup == "npm ci"
    assert inputs(repo) == ["package-lock.json", "package.json"]
    make(**{"my docs__package.json": "", "my docs__pnpm-lock.yaml": ""})
    assert detect(repo).setup == "npm ci && (cd 'my docs' && pnpm install --frozen-lockfile)"


def test_go_builds_ahead_and_brings_the_web_page_along(make):
    repo = make(**{"go.mod": "module x", "main.go": "", "a_test.go": ""})
    assert (detect(repo).kind, detect(repo).setup) == ("go", WARM)
    make(**{"web__package.json": "", "web__yarn.lock": "", "web__app.tsx": ""})
    assert detect(repo).setup == f"{WARM} && (cd web && yarn install --immutable)"
    assert inputs(repo) == ["go.mod", "web/package.json", "web/yarn.lock"]


def test_the_main_language_decides(make):
    tools = {"package.json": '{"devDependencies": {"prettier": "3"}}'}
    repo = make(**{**tools, "a.py": "", "b.py": "", "c.js": "", "static__jquery.min.js": ""})
    assert detect(repo) == Recipe()
    make(**{"d.js": "", "e.ts": ""})
    assert detect(repo).kind == "node"


def test_loose_scripts_get_the_right_machine(make):
    assert detect(make(**{"tool.mjs": ""})) == Recipe("node")


@pytest.fixture
def once():
    """ข้อความที่ไม่ซ้ำใคร image ที่เทสต์รอบก่อนทิ้งไว้จะได้ไม่ถูกหยิบมาใช้"""
    return f"true {uuid4().hex} && "


def test_what_was_installed_is_there_offline_and_only_installed_once(image, make, once):
    repo = make(
        **{"old.py": "x = 1", "requirements.txt": "", ".gitignore": "kept.txt\n", "kept.txt": "k"}
    )
    told = []
    setup = (
        once
        + "mkdir -p ~/lib obj && echo tool > ~/lib/tool && echo built > obj/built && rm -f old.py"
    )
    ready = prepare(repo, snapshot(repo), setup=setup, tell=told.append)

    (repo / "old.py").unlink()  # ไฟล์ที่ลบไปแล้วต้องไม่โผล่กลับมาจาก image ที่เตรียมไว้
    (repo / "new.py").write_text("y = 2")
    assert prepare(repo, snapshot(repo), setup=setup, tell=told.append) == ready
    assert told == [setup]
    lab = Lab(snapshot(repo), ready)
    with lab.box() as box:
        assert (
            box.run("cat ~/lib/tool obj/built; ls").output
            == "tool\nbuilt\nkept.txt\nnew.py\nobj\nrequirements.txt"
        )
        assert box.run("git ls-files").output == ".gitignore\nkept.txt\nnew.py\nrequirements.txt"
        box.run("echo again > obj/built; echo change > kept.txt")
        assert box.changed() == ("kept.txt",)

    (repo / "requirements.txt").write_text("more")
    other = prepare(repo, snapshot(repo), setup=setup)
    assert other != ready
    subprocess.run(["docker", "image", "rm", ready, other], capture_output=True)


def test_failed_setup_says_what_to_do(image, make):
    repo = make(**{"app.py": ""})
    with pytest.raises(SandboxError, match="(?s)boom.*--setup"):
        prepare(repo, snapshot(repo), setup="echo boom; exit 3")
    assert prepare(repo, snapshot(repo), setup="") == image


needs_internet = pytest.mark.skipif(
    not os.environ.get("YOK_ONLINE"), reason="ต้องโหลดของจากเน็ต เปิดด้วย YOK_ONLINE=1"
)


@needs_internet
def test_python_project_gets_its_libraries(image, make):
    text = '[project]\nname = "x"\nversion = "1"\ndependencies = ["humanize"]\n'
    test = "import humanize\n\ndef test_it():\n    assert humanize.intcomma(1000) == '1,000'\n"
    repo = make(**{"pyproject.toml": text, "x.py": "", "test_x.py": test})
    lab = Lab(snapshot(repo), prepare(repo, snapshot(repo)))
    verdict = lab.check(["python -m pytest -q", "pytest -q"])
    assert verdict.ok, verdict.output


# yarn รุ่นแรกที่หลายโปรเจคยังใช้อยู่
YARN_LOCK = """# yarn lockfile v1


ms@2.1.3:
  version "2.1.3"
  resolved "https://registry.yarnpkg.com/ms/-/ms-2.1.3.tgz#574c8138ce1d2b5861f0b44579dbadd60c6615b2"
"""


@needs_internet
@pytest.mark.parametrize(
    ("manager", "more"), [("pnpm@10.9.0", {}), ("yarn@1.22.22", {"yarn.lock": YARN_LOCK})]
)
def test_node_project_gets_its_libraries(make, manager, more):
    package = {"type": "module", "dependencies": {"ms": "2.1.3"}, "packageManager": manager}
    test = """import assert from "node:assert";
import test from "node:test";
import ms from "ms";

const day: string = "1 day";
test("days", () => assert.equal(ms(day), 86400000));
"""
    repo = make(**{"package.json": json.dumps(package), "days.test.ts": test, **more})
    lab = Lab(snapshot(repo), prepare(repo, snapshot(repo)))
    verdict = lab.check(["node --test", f"{manager.partition('@')[0]} --version"])
    assert verdict.ok, verdict.output


@needs_internet
def test_go_project_gets_its_libraries(make):
    module = "module x\n\ngo 1.24\n\nrequire github.com/google/uuid v1.6.0\n"
    sums = """github.com/google/uuid v1.6.0 h1:NIvaJDMOsjHA8n1jAhLSgzrAzy1Hgr+hNrb57e+94F0=
github.com/google/uuid v1.6.0/go.mod h1:TIyPZe4MgqvfeYDBFedMoGGpEw/LqOeaOT+nhxU+yHo=
"""
    test = """package x

import (
	"testing"

	"github.com/google/uuid"
)

func TestLength(t *testing.T) {
	if got := len(uuid.New().String()); got != 36 {
		t.Fatal(got)
	}
}
"""
    repo = make(**{"go.mod": module, "go.sum": sums, "x_test.go": test})
    lab = Lab(snapshot(repo), prepare(repo, snapshot(repo)))
    verdict = lab.check(["go test ./...", "go vet ./...", "npm --version"])
    assert verdict.ok, verdict.output


@needs_internet
def test_whole_job_on_a_dotnet_repo(tmp_path):
    shop = Path(shutil.copytree(demo.REPO.parent / "buggy-shop-dotnet", tmp_path / "shop"))
    new = "Shop.Tests/TenPiecesTests.cs"
    code = """namespace Shop.Tests;

public class TenPiecesTests
{
    [Fact]
    public void TenPiecesGetTheDiscount() => Assert.Equal(900m, Pricing.Subtotal(100m, 10));
}
"""
    scripts = {
        "tester": [
            f"```bash\ncat > {new} <<'EOF'\n{code}EOF\ndotnet test --filter TenPieces\n```",
            *["TEST: dotnet test --filter TenPieces\nSUITE: dotnet test\nTASK_DONE"] * 2,
        ],
        "fixer-1": [
            "```bash\nsed -i 's/qty > BulkQty/qty >= BulkQty/' Shop/Pricing.cs\ndotnet test\n```",
            *["TASK_DONE"] * 2,  # อาจถูกถามกลับว่าที่อื่นที่เขียนแบบเดียวกันต้องแก้ด้วยไหม
        ],
    }
    shown: list[Proof] = []

    def approve(proof):
        shown.append(proof)
        return ""

    job = BugJob(repo=shop, bug=demo.BUG, out=tmp_path / "runs")
    result = run(job, lambda actor: Scripted(scripts[actor]), approve, lambda event: None)
    assert "Expected: 900" in shown[0].output
    assert result.winner and len(result.evidence) == 3, result.repairs
    names = [line[6:] for line in result.patch.decode().splitlines() if line.startswith("+++ b/")]
    assert names == [new, "Shop/Pricing.cs"]
