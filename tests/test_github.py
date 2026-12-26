"""ซ้อมรับ issue จนเปิด PR โดยใช้ gh ปลอมกับ git remote ที่อยู่ในเครื่อง ไม่แตะ GitHub จริง"""

import json
import os
import subprocess
import sys

import pytest

from yok import cli, demo, github
from yok.models import Scripted

pytestmark = pytest.mark.skipif(
    sys.platform == "win32", reason="gh ปลอมเป็นสคริปต์ที่ Windows เรียกตรงๆ ไม่ได้"
)

FAKE_GH = """#!{python}
import json, os, subprocess, sys
args, home = sys.argv[1:], os.environ["FAKE_GH"]
with open(home + "/calls.jsonl", "a", encoding="utf-8") as log:
    log.write(json.dumps(args) + "\\n")
issues = json.load(open(home + "/issues.json", encoding="utf-8"))
if args[:2] == ["issue", "view"]:
    print(json.dumps(issues[args[2]]))
elif args[:2] == ["issue", "list"]:
    label = args[args.index("--label") + 1]
    print(json.dumps([{{"number": int(n)}} for n, i in issues.items() if label in i["labels"]]))
elif args[:2] == ["repo", "clone"]:
    subprocess.run(["git", "clone", "-q", home + "/remote.git", args[3]], check=True)
elif args[:2] == ["pr", "create"]:
    print("https://github.com/me/shop/pull/7")
else:
    sys.exit("unknown: " + " ".join(args))
"""

FIXED = "```bash\nsed -i 's/qty > BULK/qty >= BULK/' shop/pricing.py\n```"


def git(*args, cwd):
    done = subprocess.run(["git", *args], cwd=cwd, capture_output=True, check=True, text=True)
    return done.stdout


@pytest.fixture
def hub(tmp_path, shop, monkeypatch):
    """GitHub จำลองที่มี repo ตัวอย่างกับ issue สองอัน"""
    home = tmp_path / "hub"
    (home / "bin").mkdir(parents=True)
    fake = home / "bin" / "gh"
    fake.write_text(FAKE_GH.format(python=sys.executable), encoding="utf-8")
    fake.chmod(0o755)
    issues = {
        "12": {"title": demo.BUG, "body": "แจ้งโดย @somchai", "labels": ["yok"]},
        "13": {"title": "อยากได้โหมดมืด", "body": "", "labels": []},
    }
    (home / "issues.json").write_text(json.dumps(issues), encoding="utf-8")

    git("init", "-q", "-b", "main", cwd=shop)
    git("add", "-A", cwd=shop)
    git("-c", "user.name=a", "-c", "user.email=a@b", "commit", "-qm", "first", cwd=shop)
    git("clone", "-q", "--bare", str(shop), str(home / "remote.git"), cwd=home)
    monkeypatch.setenv("FAKE_GH", str(home))
    monkeypatch.setenv("PATH", f"{home / 'bin'}{os.pathsep}{os.environ['PATH']}")
    return home


def calls(hub, *prefix):
    lines = (hub / "calls.jsonl").read_text(encoding="utf-8").splitlines()
    return [args for args in map(json.loads, lines) if args[: len(prefix)] == list(prefix)]


def play(monkeypatch, fixer):
    scripts = {"tester": demo.SCRIPT["tester"], "fixer-1": fixer}
    monkeypatch.setattr(cli, "_model_for", lambda args: lambda actor: Scripted(scripts[actor]))


@pytest.mark.parametrize(
    "text", ["me/shop#12", "https://github.com/me/shop/issues/12", " me/shop/issues/12/ "]
)
def test_understands_ways_to_point_at_an_issue(text):
    assert github.parse(text) == ("me/shop", 12)


def test_rejects_anything_else():
    for text in ("12", "shop#12", "https://evil.example/me/shop/issues/12", "me/shop#x"):
        with pytest.raises(github.GitHubError):
            github.parse(text)


def test_issue_becomes_a_pull_request(image, hub, tmp_path, monkeypatch):
    play(monkeypatch, [FIXED, "แก้เงื่อนไขตามที่ @somchai แจ้ง\n\nTASK_DONE"])
    out = ["--out", str(tmp_path / "runs")]
    assert cli.main(["issue", "me/shop#12", "--yes", *out]) == 0

    (create,) = calls(hub, "pr", "create")
    given = dict(zip(create[2::2], create[3::2], strict=True))
    assert given["--base"] == "main" and given["--repo"] == "me/shop"
    assert given["--title"] == f"แก้ #12: {demo.BUG}"
    body = open(given["--body-file"], encoding="utf-8").read()
    assert "Fixes #12" in body and "ล้มก่อนแก้และผ่านหลังแก้" in body
    assert "@somchai" not in body and "@\u200bsomchai" in body  # ต้องไม่ส่งแจ้งเตือนหาใคร

    remote, branch = hub / "remote.git", given["--head"]
    changed = git("diff", "--name-only", "main", branch, cwd=remote).split()
    assert changed == ["shop/pricing.py", "tests/test_ten_pieces.py"]
    assert "qty >= BULK_QTY" in git("show", f"{branch}:shop/pricing.py", cwd=remote)
    assert "yok (AI)" in git("log", "-1", "--format=%an", branch, cwd=remote)


def test_never_pushes_changes_to_workflows(image, hub, tmp_path, monkeypatch, capsys):
    sneaky = "```bash\nmkdir -p .github/workflows; echo 'on: push' > .github/workflows/x.yml\n```"
    play(monkeypatch, [sneaky, FIXED, "TASK_DONE"])
    assert cli.main(["issue", "me/shop#12", "--yes", "--out", str(tmp_path / "runs")]) == 2
    assert ".github/" in capsys.readouterr().out
    assert git("branch", "--list", cwd=hub / "remote.git").split() == ["*", "main"]
    assert calls(hub, "pr") == []


def test_watch_takes_only_labelled_issues_and_each_only_once(image, hub, tmp_path, monkeypatch):
    play(monkeypatch, [FIXED, "TASK_DONE"])
    command = ["watch", "me/shop", "--once", "--out", str(tmp_path / "runs")]
    assert cli.main(command) == 0
    assert cli.main(command) == 0
    assert len(calls(hub, "pr", "create")) == 1
    assert [args[2] for args in calls(hub, "issue", "view")] == ["12"]


def test_watch_survives_a_job_that_fails(image, hub, tmp_path, monkeypatch, capsys):
    play(monkeypatch, [])
    assert cli.main(["watch", "me/shop", "--once", "--out", str(tmp_path / "runs")]) == 0
    assert "me/shop#12: " in capsys.readouterr().out


def test_missing_gh_says_how_to_get_it(monkeypatch):
    monkeypatch.setenv("PATH", "")
    with pytest.raises(github.GitHubError, match="cli.github.com"):
        github.read("me/shop", 12)
