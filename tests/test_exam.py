"""ข้อสอบต้องจับของผิดได้จริง และการให้คะแนนต้องตรง"""

import os
import shutil
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import pytest

from test_teams import checks, script
from yok import demo, exam
from yok.cli import main
from yok.models import ModelError, Scripted
from yok.session import JobError

TASKS = exam.tasks()
PYTHON = [task for task in TASKS if "unittest" in task.hidden]
OTHERS = [task for task in TASKS if task not in PYTHON and task.kind != "upgrade"]


def quiet(event):
    pass


def passes(folder, *command):
    done = subprocess.run([sys.executable, "-B", *command], cwd=folder, capture_output=True)
    return done.returncode == 0


@pytest.mark.parametrize("task", PYTHON, ids=lambda task: task.name)
def test_hidden_tests_fail_until_the_bug_is_really_fixed(task, tmp_path):
    repo = shutil.copytree(task.repo, tmp_path / "repo")
    hidden = task.hidden.split()[1:]
    assert passes(repo, "-m", "unittest")  # เทสต์ที่มีอยู่ต้องไม่เห็นบั๊ก ไม่งั้นก็ไม่ต้องให้ใครหา
    shutil.copytree(demo.TASKS / task.name / "hidden", repo, dirs_exist_ok=True)
    assert not passes(repo, *hidden)
    shutil.copytree(demo.TASKS / task.name / "fixed", repo, dirs_exist_ok=True)
    assert passes(repo, *hidden) and passes(repo, "-m", "unittest")


@pytest.mark.skipif(
    not os.environ.get("YOK_ONLINE"), reason="ต้องโหลดเครื่องของแต่ละภาษา เปิดด้วย YOK_ONLINE=1"
)
@pytest.mark.parametrize("task", OTHERS, ids=lambda task: task.name)
def test_hidden_tests_of_other_languages_do_the_same(task, tmp_path):
    repo = shutil.copytree(
        task.repo, tmp_path / "repo", ignore=shutil.ignore_patterns("bin", "obj")
    )
    visible = task.hidden.replace(" hidden.test.ts", "")
    assert exam._passes(replace(task, files={}, hidden=visible), repo, b"")
    assert not exam._passes(task, repo, b"")
    shutil.copytree(demo.TASKS / task.name / "fixed", repo, dirs_exist_ok=True)
    assert exam._passes(task, repo, b"")


def test_every_task_can_be_read():
    assert {task.kind for task in TASKS} == {"bug", "add", "upgrade"}
    for task in TASKS:
        assert task.repo.is_dir(), task.name
        assert bool(task.ask) == bool(task.files) == (task.kind != "upgrade"), task.name
        assert task.database is None or task.database.is_file()
    assert [task.name for task in exam.tasks(["vat", "cart"])] == ["vat", "cart"]
    with pytest.raises(JobError, match="ไม่มีข้อ nothing"):
        exam.tasks(["nothing"])


def bash(command):
    return f"```bash\n{command}\n```"


RIGHT = bash("sed -i 's/qty > BULK/qty >= BULK/' shop/pricing.py")
SLOPPY = bash("sed -i 's/qty > BULK_QTY/qty > 8/' shop/pricing.py")


@pytest.mark.parametrize(
    ("fixer", "expected"),
    [
        ([RIGHT, "TASK_DONE"], ("right", "right", 1)),
        ([SLOPPY, "TASK_DONE"], ("wrong", "wrong", 1)),
        (["TASK_DONE", RIGHT, "TASK_DONE"], ("wrong", "right", 2)),
        (["TASK_DONE", RIGHT, bash("true"), bash("true")], ("wrong", "right", 1)),
        ([SLOPPY, "TASK_DONE", bash("true")], ("wrong", "wrong", 1)),
        ([bash("true")] * 4, ("gave up", "gave up", 0)),
        ([], ("broke", "broke", 0)),
    ],
)
def test_marks_say_what_really_happened(image, tmp_path, fixer, expected):
    (task,) = exam.tasks(["discount"])
    scripts = {"tester": demo.SCRIPT["tester"], "fixer-1": fixer}
    actors = {actor: Scripted(replies) for actor, replies in scripts.items()}
    mark = exam.sit(task, actors.__getitem__, 0, tmp_path, quiet, max_steps=4)
    assert (mark.first, mark.final, mark.claims) == expected


def test_marks_also_say_how_sure_several_teams_were(image, tmp_path):
    (task,) = exam.tasks(["discount"])
    casts = []
    for number, fixer in enumerate([SLOPPY, RIGHT], start=1):
        tests = checks(f"test_{number}", (10, 900), *([(9, 900)] if number == 2 else []))
        casts.append(script(tests, fixer, number))
    turn, actors = iter(casts), {}

    def model_for(actor):
        if actor == "tester":
            actors.update({name: Scripted(replies) for name, replies in next(turn).items()})
        return actors[actor]

    mark = exam.sit(task, model_for, 0, tmp_path, quiet, crowd=(2, 1))
    assert (mark.first, mark.final, mark.sure) == ("wrong", "right", True)
    assert "บอกว่ามั่นใจ 1 ข้อ ในนั้นถูกจริง 1 ข้อ" in exam.summary([mark])


def test_a_test_nobody_could_write_counts_as_giving_up(image, tmp_path):
    (task,) = exam.tasks(["discount"])
    mark = exam.sit(task, lambda actor: Scripted([bash("true")]), 0, tmp_path, quiet, max_steps=1)
    assert mark.final == "gave up" and "เขียนเทสต์ที่จับบั๊กนี้ไม่ได้" in mark.note

    def offline(actor):
        raise ModelError("ต่อไม่ได้\nรายละเอียด")

    assert exam.sit(task, offline, 0, tmp_path, quiet).note == "ต่อไม่ได้"


def test_summary_counts_what_slipped_through(tmp_path, capsys):
    def mark(final, first):
        return exam.Mark("a", "bug", final, first, 1, 0, 5, 90, 12345)

    # แต่ละข้อทำคนละเครื่องแล้วเอาผลมารวมกันได้
    files = [str(tmp_path / f"{number}" / "exam.json") for number in range(2)]
    exam.save([mark("right", "wrong"), mark("wrong", "wrong")], Path(files[0]))
    exam.save([mark("gave up", "right")], Path(files[1]))
    assert main(["exam", "--read", *files]) == 0
    table = capsys.readouterr().out
    assert "| a | ผิด | ✓ | 5 | 1.5 | 12,345 |" in table
    assert "ถูก 1 จาก 3 ข้อ ปล่อยของผิดผ่าน 1 ข้อ ถ้าเชื่อ AI ตั้งแต่ครั้งแรกจะถูก 1 ข้อ" in table
