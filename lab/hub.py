"""A pretend GitHub around one exam task, to rehearse the whole issue workflow without touching the real one.

hub.py make TASK            : the repository, the issue and a gh that only knows this folder
hub.py grade TASK RUNS TEAMS: mark the answer that was chosen, and the answer of every team by itself
"""
import base64, gzip, json, os, shutil, subprocess, sys
from pathlib import Path

sys.path.insert(0, "tests")
from test_github import FAKE_GH  # noqa: E402

from yok import exam  # noqa: E402

home = Path(os.environ["FAKE_GH"])
EXTRA = {
    # not part of the exam: something new, to rehearse the planning step
    "try-installments": ("examples/buggy-shop", "add", "อยากให้แบ่งจ่ายเป็นงวดได้ ทำฟังก์ชัน split(total, months) ใน shop/installments.py คืน list ของยอดแต่ละงวด รวมกันต้องเท่ายอดเต็มพอดี เศษสตางค์ให้ไปอยู่งวดแรก"),
}


def task_of(name):
    if name in EXTRA:
        repo, kind, ask = EXTRA[name]
        return Path(repo), kind, ask, None
    (task,) = exam.tasks([name])
    return task.repo, task.kind, task.ask, task


def git(*args, cwd):
    subprocess.run(["git", "-c", "user.name=a", "-c", "user.email=a@b", *args], cwd=cwd, check=True, stdout=subprocess.DEVNULL)


def make(name):
    repo, kind, ask, _ = task_of(name)
    (home / "bin").mkdir(parents=True)
    (home / "bin" / "gh").write_text(FAKE_GH.format(python="/usr/bin/env python3"), encoding="utf-8")
    wish = "เพิ่มของใหม่" if kind == "add" else "แก้ของที่พัง"
    body = f"### อยากให้ทำอะไร\r\n\r\n{wish}\r\n\r\n### โฟลเดอร์\r\n\r\n.\r\n\r\n### เล่าให้ฟัง\r\n\r\n{ask.strip()}\r\n"
    issue = {"title": "yok: ", "body": body, "labels": ["yok"]}
    (home / "issues.json").write_text(json.dumps({"12": issue}), encoding="utf-8")
    (home / "comments.json").write_text("[]", encoding="utf-8")
    work = home / "work"
    shutil.copytree(repo, work, ignore=shutil.ignore_patterns("bin", "obj", "__pycache__", "node_modules"))
    git("init", "-q", "-b", "main", cwd=work)
    git("add", "-A", cwd=work)
    git("commit", "-qm", "first", cwd=work)
    git("clone", "-q", "--bare", str(work), str(home / "remote.git"), cwd=home)
    shutil.rmtree(work)


def grade(name, runs, teams):
    repo, kind, ask, task = task_of(name)

    def right(folder):
        try:
            done = json.loads((folder / "summary.json").read_text(encoding="utf-8"))
        except FileNotFoundError:
            return None, None
        if not done["solved"]:
            return "gave up", done
        if not task:
            return "unknown", done
        return ("right" if exam._passes(task, repo, (folder / "patch.diff").read_bytes()) else "wrong"), done

    marks = {"task": name, "kind": kind, "teams": {}}
    for trace in sorted(Path(teams).rglob("trace.jsonl")):
        number = "".join(filter(str.isdigit, trace.relative_to(teams).parts[0]))
        verdict, done = right(trace.parent)
        last = json.loads(trace.read_text(encoding="utf-8").splitlines()[-1])
        marks["teams"][number] = {"verdict": verdict, "seconds": last["t"], "cpu": ""}
    for folder in sorted(Path(runs).glob("2*")):
        verdict, done = right(folder)
        marks.update(final=verdict, sure=done and done["sure"])
    print("EXAM-JSON\n" + json.dumps(marks, ensure_ascii=False) + "\nEXAM-END")
    for trace in sorted(Path(runs).glob("2*/trace.jsonl")):
        print("TRACE-BEGIN")
        print(base64.encodebytes(gzip.compress(trace.read_bytes())).decode(), end="")
        print("TRACE-END")
    print("COMMENTS\n" + "\n=====\n".join(json.loads((home / "comments.json").read_text(encoding="utf-8"))))


{"make": make, "grade": grade}[sys.argv[1]](*sys.argv[2:])
