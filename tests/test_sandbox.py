"""เทสต์ของ sandbox ส่วนใหญ่รันกับ Docker จริง"""

import io
import subprocess
import tarfile
import time

import pytest

from yok import sandbox
from yok.lab import Lab
from yok.sandbox import Sandbox, SandboxError, snapshot


@pytest.fixture
def repo(tmp_path):
    root = tmp_path / "repo"
    (root / "tests").mkdir(parents=True)
    (root / "app.py").write_bytes(b"one\ntwo\n")
    (root / "windows.txt").write_bytes(b"one\r\ntwo\r\n")
    (root / "ภาษาไทย.txt").write_text("สวัสดี\n", encoding="utf-8")
    (root / "gone.txt").write_text("bye\n")
    (root / "tests" / "test_app.py").write_text("assert True\n")
    return root


@pytest.fixture
def box(repo, image):
    with Sandbox(snapshot(repo), image, timeout=20) as box:
        yield box


def names(files):
    with tarfile.open(fileobj=io.BytesIO(files.tar)) as tar:
        return set(tar.getnames())


def test_a_download_that_fails_for_a_moment_is_tried_again(monkeypatch):
    results = [1, 0]
    monkeypatch.setattr(sandbox.time, "sleep", lambda _: None)
    monkeypatch.setattr(
        sandbox.subprocess,
        "run",
        lambda command, **_: subprocess.CompletedProcess(command, results.pop(0)),
    )
    sandbox._show(["docker", "pull", "python"])
    assert results == []
    results = [1, 1, 1]
    with pytest.raises(SandboxError, match="docker pull python"):
        sandbox._show(["docker", "pull", "python"])


def test_snapshot_leaves_out_secrets_and_junk(repo):
    for path in (".git/config", ".venv/x", "web/node_modules/x", "a/__pycache__/x", "runs/x"):
        (repo / path).parent.mkdir(parents=True, exist_ok=True)
        (repo / path).write_text("x")
    for name in (".env", ".env.local", ".env.example", "server.pem", "site.pfx"):
        (repo / name).write_text("x")
    assert names(snapshot(repo, skip=repo / "runs")) == {
        ".env.example", "a", "app.py", "gone.txt", "tests", "tests/test_app.py", "web",
        "windows.txt", "ภาษาไทย.txt",
    }  # fmt: skip


def test_one_file_can_be_swapped_without_touching_the_repo(repo, image):
    files = snapshot(repo).replace({"app.py": b"three\n", "tests/test_app.py": b""})
    with Sandbox(files, image, extras={"/opt/tool/run": b"#!/bin/sh\necho ran\n"}) as box:
        assert box.run("cat app.py; wc -c < tests/test_app.py; ls").output.startswith(
            "three\n0\napp.py"
        )
        assert box.edited() == ()
        # ของที่วางไว้นอก repo ใช้ได้แต่แก้ไม่ได้
        assert box.run("/opt/tool/run").output == "ran"
        box.run("echo x >> /opt/tool/run; rm -f /opt/tool/run")
        assert box.read("/opt/tool/run") == b"#!/bin/sh\necho ran\n"
        assert box.read("/work/app.py") == b"three\n"
    assert (repo / "app.py").read_bytes() == b"one\ntwo\n"


def test_run_reports_exit_code_and_both_streams(box):
    result = box.run("echo ออก; echo err >&2; exit 7")
    assert (result.exit_code, result.output) == (7, "ออก\nerr")


def test_files_stay_between_commands_but_cd_does_not(box):
    box.run("cd tests && export X=1 && echo hi > new.txt")
    assert box.run('pwd; echo "x=$X"; cat tests/new.txt').output == "/work\nx=\nhi"


def test_runs_as_plain_user_without_network(box):
    assert box.run("id -u").output == "1000"
    probe = "import socket; socket.create_connection(('1.1.1.1', 53), 3)"
    assert box.run(f'python -c "{probe}"').exit_code != 0


def test_slow_command_is_stopped(box):
    result = box.run("echo start; sleep 30", timeout=1)
    assert result.exit_code == 124
    assert result.output.startswith("start") and "still running after 1 seconds" in result.output
    assert box.run("echo ok").output == "ok"


def test_background_process_does_not_block(box):
    started = time.monotonic()
    assert box.run("sleep 15 & echo go").output == "go"
    assert time.monotonic() - started < 10


def test_long_output_keeps_both_ends(box):
    output = box.run("seq 1 200000").output
    assert output.startswith("1\n2\n") and output.endswith("200000")
    assert "bytes cut" in output and len(output) < 11_000


def test_script_can_be_longer_than_a_windows_command_line(box):
    script = "cat > big.txt <<'EOF'\n" + "ก" * 60_000 + "\nEOF\nwc -c < big.txt"
    assert box.run(script).output == "180001"


def test_diff_applies_to_a_clean_copy(repo, image, box):
    box.run(
        "sed -i 's/two/2/' app.py windows.txt; rm gone.txt; mkdir sub; echo new > sub/ใหม่.txt;"
        " head -c 300 /dev/urandom > blob.bin; mkdir obj; echo junk > obj/build.dll;"
        " md5sum app.py windows.txt sub/* blob.bin > /tmp/sums"
    )
    sums = box.run("cat /tmp/sums").output
    patch = box.diff()
    assert b"build.dll" not in patch
    with Sandbox(snapshot(repo), image) as clean:
        clean.apply(patch)
        assert clean.run(f"md5sum -c - <<'EOF'\n{sums}\nEOF").exit_code == 0
        assert clean.run("test ! -e gone.txt").exit_code == 0
    # ไฟล์จริงบนเครื่องต้องไม่ถูกแตะ
    assert (repo / "app.py").read_bytes() == b"one\ntwo\n"
    assert (repo / "gone.txt").exists()


def test_rewriting_a_windows_file_shows_only_the_real_change(repo, image):
    (repo / "windows.txt").write_bytes(b"one\r\ntwo\r\nthree\r\n")
    (repo / "open end.txt").write_bytes(b"one\r\ntwo")
    (repo / "mixed.txt").write_bytes(b"one\r\ntwo\n")
    with Sandbox(snapshot(repo), image) as box:
        box.run(
            "printf 'one\\n2\\nthree\\n' > windows.txt; printf 'one\\n2' > 'open end.txt';"
            " printf 'one\\r\\n2\\n' > mixed.txt"
        )
        assert box.lines() == 6  # ไฟล์ละหนึ่งบรรทัด นับลบหนึ่งเพิ่มหนึ่ง
        assert box.run("od -c windows.txt | head -1").output.count("\\r") == 3
        patch = box.diff()
        assert b"+2\r\n" in patch and b"+2\n\\ No newline" in patch
    with Sandbox(snapshot(repo), image) as clean:
        clean.apply(patch)
        assert (
            clean.run("cat windows.txt 'open end.txt' mixed.txt | od -c").output.count("\\r") == 5
        )


def test_diff_can_leave_out_protected_files(box):
    box.run("echo cheat > tests/test_app.py; echo fix >> app.py")
    patch = box.diff(exclude=["tests"])
    assert b"fix" in patch and b"cheat" not in patch
    assert box.changed(["tests"]) == ("tests/test_app.py",)
    assert box.changed([]) == ()


def test_a_published_site_is_not_part_of_the_change(box):
    box.run(
        "echo fix >> app.py; mkdir -p 'my out/wwwroot';"
        " touch 'my out/Shop.deps.json' 'my out/Shop.dll' 'my out/wwwroot/site.css'"
    )
    assert box.changed() == ("app.py",)


def test_diff_survives_a_commit_by_the_model(box):
    box.run("echo fix >> app.py; git commit -qam mine")
    assert b"+fix" in box.diff()


def test_diff_fails_loudly_when_git_is_gone(box):
    box.run("rm -rf .git")
    with pytest.raises(SandboxError):
        box.diff()


def test_failed_command_is_not_mistaken_for_a_docker_problem(box):
    assert box.run("echo 'Error response from daemon: nope' >&2; exit 1").exit_code == 1


def test_docker_problem_is_not_mistaken_for_a_failed_command(repo, image):
    with Sandbox(snapshot(repo), image) as box:
        box.close()
        with pytest.raises(SandboxError):
            box.run("true")


def test_counts_only_what_changed_after_the_starting_patches(repo, image, box):
    box.run("echo first > start.txt")
    with Sandbox(snapshot(repo), image, patches=[box.diff(), b""]) as later:
        assert later.run("cat start.txt").output == "first"
        assert later.diff() == b""
        later.run("sed -i 's/two/2/' app.py; echo a > new.txt; echo b >> new.txt; rm gone.txt")
        assert later.changed() == ("app.py", "gone.txt", "new.txt")
        assert later.edited() == ("app.py", "gone.txt")
        assert later.lines() == 5  # แก้หนึ่งบรรทัดนับสอง เพิ่มสอง ลบหนึ่ง
        assert later.lines(exclude=["new.txt"]) == 3


def test_lab_checks_in_clean_copies_and_stops_at_the_first_failure(repo, image):
    lab = Lab(snapshot(repo), image)
    assert lab.check(["touch dirty", "test -e dirty"]).ok
    verdict = lab.check(["true", "test -e dirty", "echo never"])
    assert not verdict.ok and "test -e dirty" in verdict.output and "never" not in verdict.output
    assert lab.check(["no-such-command"]).could_not_run


def test_gpt_models_find_their_favourite_command(repo, image):
    patch = "*** Begin Patch\n*** Update File: app.py\n@@\n one\n-two\n+2\n*** End Patch"
    with Lab(snapshot(repo), image).box() as box:
        assert box.run(f"apply_patch <<'PATCH'\n{patch}\nPATCH").output == "wrote app.py"
        assert box.run("cat app.py").output == "one\n2"


def test_lab_combines_patches_and_cleans_up(repo, image):
    lab = Lab(snapshot(repo), image)
    with lab.box() as one, lab.box() as two:
        one.run("echo a > a.txt")
        two.run("echo b > b.txt")
        both = lab.combine(one.diff(), b"", two.diff())
        assert lab.check(["cat a.txt b.txt"], both).ok
        lab.close()
        with pytest.raises(SandboxError):
            one.run("true")
    with pytest.raises(SandboxError), lab.box():
        pass
