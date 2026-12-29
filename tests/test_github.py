"""ซ้อมรับ issue จนเปิด PR โดยใช้ gh ปลอมกับ git remote ที่อยู่ในเครื่อง ไม่แตะ GitHub จริง"""

import json
import os
import socket
import subprocess
import sys

import pytest

from yok import bugs, cli, demo, github, models
from yok.agents import Repair
from yok.loop import Usage
from yok.models import ModelError, Scripted
from yok.sandbox import SandboxError
from yok.session import Result, conclude, open_run

pytestmark = pytest.mark.skipif(
    sys.platform == "win32", reason="gh ปลอมเป็นสคริปต์ที่ Windows เรียกตรงๆ ไม่ได้"
)

FAKE_GH = """#!{python}
import json, os, subprocess, sys
args, home = sys.argv[1:], os.environ["FAKE_GH"]
with open(home + "/calls.jsonl", "a", encoding="utf-8") as log:
    log.write(json.dumps(args) + "\\n")
issues = json.load(open(home + "/issues.json", encoding="utf-8"))
comments = json.load(open(home + "/comments.json", encoding="utf-8"))
if args[:2] == ["issue", "view"]:
    issue = issues[args[2]]
    link = f"https://github.com/me/shop/issues/{{args[2]}}#issuecomment-"
    bot = {{"authorAssociation": "NONE", "viewerDidAuthor": True}}
    thread = [
        {{**(one if isinstance(one, dict) else {{**bot, "body": one}}), "url": link + str(place)}}
        for place, one in enumerate(comments, 1)
    ]
    labels = [{{"name": name}} for name in issue.get("labels", [])]
    print(json.dumps({{**issue, "labels": labels, "comments": thread}}))
elif args[:2] == ["issue", "list"]:
    label = args[args.index("--label") + 1]
    print(json.dumps([{{"number": int(n)}} for n, i in issues.items() if label in i["labels"]]))
elif args[:2] == ["repo", "clone"]:
    git = ["git", "clone", "-q", *args[args.index("--") + 1:], "file://" + home + "/remote.git"]
    subprocess.run([*git, args[3]], check=True)
elif args[:2] == ["repo", "view"]:
    print("main")
elif args[:2] == ["issue", "comment"]:
    comments.append(args[-1])
    print(f"https://github.com/me/shop/issues/{{args[2]}}#issuecomment-{{len(comments)}}")
elif args[0] == "api" and "matching-refs" in args[1]:
    find = ["git", "for-each-ref", "--format=%(refname)", "refs/" + args[1].split("refs/")[1] + "*"]
    refs = subprocess.run(find, cwd=home + "/remote.git", capture_output=True, text=True).stdout
    print(json.dumps([{{"ref": ref}} for ref in refs.split()]))
elif args[:3] == ["api", "--method", "PATCH"]:
    comments[int(args[3].split("/")[-1]) - 1] = args[-1].removeprefix("body=")
elif args[0] == "api":
    print(comments[int(args[1].split("/")[-1]) - 1])
elif args[:2] == ["pr", "list"]:
    state = args[args.index("--state") + 1]
    print(open(home + "/" + state).read() if os.path.exists(home + "/" + state) else "[]")
elif args[:2] == ["pr", "create"]:
    if os.path.exists(home + "/no-pr"):
        sys.exit("GitHub Actions is not permitted to create or approve pull requests")
    print("https://github.com/me/shop/pull/7")
else:
    sys.exit("unknown: " + " ".join(args))
json.dump(comments, open(home + "/comments.json", "w", encoding="utf-8"))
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
    (home / "comments.json").write_text("[]", encoding="utf-8")

    git("init", "-q", "-b", "main", cwd=shop)
    git("add", "-A", cwd=shop)
    git("-c", "user.name=a", "-c", "user.email=a@b", "commit", "-qm", "first", cwd=shop)
    git("clone", "-q", "--bare", str(shop), str(home / "remote.git"), cwd=home)
    monkeypatch.setenv("FAKE_GH", str(home))
    monkeypatch.setenv("PATH", f"{home / 'bin'}{os.pathsep}{os.environ['PATH']}")
    return home


def told(hub):
    """ข้อความทั้งหมดใน issue ตามที่เห็นตอนนี้"""
    thread = json.loads((hub / "comments.json").read_text(encoding="utf-8"))
    return [one["body"] if isinstance(one, dict) else one for one in thread]


def reply(hub, body, who="OWNER"):
    """คนตอบต่อท้ายใน issue"""
    thread = json.loads((hub / "comments.json").read_text(encoding="utf-8"))
    thread.append({"body": body, "authorAssociation": who, "viewerDidAuthor": False})
    (hub / "comments.json").write_text(json.dumps(thread), encoding="utf-8")


def branches(hub):
    names = git(
        "for-each-ref", "--format=%(refname:short)", "refs/heads/yok", cwd=hub / "remote.git"
    )
    return names.split()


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


FORM = """### อยากให้ทำอะไร

แก้ของที่พัง

### โฟลเดอร์

parts/shop

### เล่าให้ฟัง

ลูกค้าโทรมาบ่น
"""


def test_an_issue_can_point_at_a_folder_and_drop_the_form_headings(tmp_path):
    issue = github.Issue("me/shop", 1, "yok: ส่วนลดหาย", FORM)
    assert issue.text == "ส่วนลดหาย\n\nลูกค้าโทรมาบ่น" and issue.fix_title == "แก้ #1: ส่วนลดหาย"
    assert github.Issue("me/shop", 2, "yok:", FORM).fix_title == "แก้ #2: ลูกค้าโทรมาบ่น"
    wish = github.Issue("me/shop", 3, "yok:", FORM.replace("แก้ของที่พัง", "เพิ่มของใหม่"))
    assert (issue.new, wish.new, wish.fix_title) == (False, True, "เพิ่ม #3: ลูกค้าโทรมาบ่น")
    # repo ที่ไม่มีแบบฟอร์มใช้ป้ายที่ GitHub มีให้อยู่แล้ว
    assert github.Issue("me/shop", 4, "คูปอง", "", labels=("yok", "enhancement")).new
    assert not github.Issue("me/shop", 4, "คูปอง", "", labels=("yok",)).new
    (tmp_path / "parts" / "shop").mkdir(parents=True)
    assert issue.place(tmp_path) == tmp_path / "parts" / "shop"
    assert github.Issue("me/shop", 1, "x", "").place(tmp_path) == tmp_path
    for folder in ("../", "/etc", "missing"):
        with pytest.raises(github.GitHubError, match="ไม่พบโฟลเดอร์"):
            github.Issue("me/shop", 1, "x", f"### Folder\n\n{folder}").place(tmp_path / "parts")


def test_reads_a_form_whose_lines_end_the_windows_way(hub):
    form = {"title": "yok: ", "body": FORM.replace("\n", "\r\n")}
    (hub / "issues.json").write_text(json.dumps({"14": form}), encoding="utf-8")
    assert github.read("me/shop", 14) == github.Issue("me/shop", 14, "yok: ", FORM.strip())


def test_progress_is_told_in_the_issue_even_without_the_right_to_open_a_pull_request(
    image, hub, tmp_path, monkeypatch
):
    (hub / "no-pr").touch()
    monkeypatch.setenv("GITHUB_RUN_ID", "77")
    play(monkeypatch, [FIXED, "เงื่อนไขผิด\n\nTASK_DONE"])
    out = ["--out", str(tmp_path / "runs")]
    assert cli.main(["issue", "me/shop#12", "--yes", "--comment", *out]) == 0
    start, end = (args[-1] for args in calls(hub, "issue", "comment"))
    assert "กำลังทำอยู่" in start and "me/shop/actions/runs/77" in start
    assert "https://github.com/me/shop/compare/main...yok/issue-12-" in end
    assert "quick_pull=1" in end and "Fixes+%2312" in end
    # อ่านจบในมือถือได้เลย ทั้งเหตุผล หลักฐาน และโค้ดที่เปลี่ยน
    assert "เงื่อนไขผิด" in end and "ล้มก่อนแก้และผ่านหลังแก้" in end and "+    if qty >=" in end


def test_failure_is_told_in_the_issue_too(image, hub, tmp_path, monkeypatch):
    play(monkeypatch, [])
    out = ["--out", str(tmp_path / "runs")]
    assert cli.main(["issue", "me/shop#12", "--yes", "--comment", *out]) == 2
    assert "บทของโมเดลปลอมหมดแล้ว" in calls(hub, "issue", "comment")[-1][-1]


def test_a_stop_is_told_in_the_issue_too(hub, tmp_path, monkeypatch):
    def stop(*_):
        raise KeyboardInterrupt

    play(monkeypatch, [])
    monkeypatch.setattr(cli.bugs, "run", stop)
    out = ["--out", str(tmp_path / "runs")]
    assert cli.main(["issue", "me/shop#12", "--yes", "--comment", *out]) == 130
    assert calls(hub, "issue", "comment")[-1][-1].startswith("หยุดก่อนจะทำเสร็จ")


def test_a_reply_carries_on_from_the_earlier_branch(image, hub, tmp_path, monkeypatch):
    out = ["--yes", "--comment", "--out", str(tmp_path / "runs")]
    play(monkeypatch, [FIXED, "แก้แล้ว\n\nTASK_DONE"])
    assert cli.main(["issue", "me/shop#12", *out]) == 0
    first = branches(hub)[0]

    reply(hub, "ฉันก็เจอ", "NONE")
    reply(hub, "ขอบคุณ\r\nแต่ 20 ชิ้นต้องลด 20%")
    seen = github.read("me/shop", 12)
    assert (seen.branch, seen.fix_title) == (first, "แก้ #12: ขอบคุณ")
    assert seen.text.startswith(demo.BUG) and seen.text.endswith("แต่ 20 ชิ้นต้องลด 20%")
    assert "ฉันก็เจอ" not in seen.text and "\r" not in seen.text

    test = "tests/test_twenty.py"
    more = (
        f"```bash\ncat > {test} <<'END'\nimport unittest\nfrom shop.pricing import subtotal\n"
        "class T(unittest.TestCase):\n    def test_it(self):\n"
        "        self.assertEqual(subtotal(100, 20), 1600)\nEND\n```"
    )
    ready = "ลด 20%\nTEST: python -m unittest tests.test_twenty -q\nSUITE: none\nTASK_DONE"
    rule = (
        "```bash\nsed -i 's/1 - BULK_DISCOUNT/1 - (0.2 if qty >= 20 else BULK_DISCOUNT)/' "
        "shop/pricing.py\n```"
    )
    scripts = {"tester": [more, ready, ready], "fixer-1": [rule, "เพิ่มแล้ว\nTASK_DONE"]}
    monkeypatch.setattr(cli, "_model_for", lambda args: lambda actor: Scripted(scripts[actor]))
    (hub / "open").write_text('[{"url": "https://github.com/me/shop/pull/7"}]')
    assert cli.main(["issue", "me/shop#12", *out]) == 0
    # ทำต่อใน branch เดิม PR เดิมจึงได้ของใหม่ไปเอง
    assert branches(hub) == [first]
    assert len(git("log", "--oneline", f"main..{first}", cwd=hub / "remote.git").splitlines()) == 2
    assert len(calls(hub, "pr", "create")) == 1 and "pull/7" in told(hub)[-1]

    reply(hub, "30 ชิ้นลด 30%")
    assert github.read("me/shop", 12).branch == first
    (hub / "merged").write_text('[{"number": 7}]')  # รวมเข้าไปแล้ว เริ่มใหม่จากของปัจจุบัน
    again = github.read("me/shop", 12)
    assert again.branch == "" and again.done == 2 and again.text.endswith("30 ชิ้นลด 30%")


def test_every_reply_is_dealt_with_once(hub, monkeypatch):
    monkeypatch.setenv("GITHUB_EVENT_NAME", "issue_comment")
    done = "That was done earlier"

    def look(board=None):
        return github.read("me/shop", 12, board)

    def say(text, mark):
        return github.comment(look(), text, mark)

    # รอบแรกทำไม่สำเร็จ โค้ดจึงยังไม่มีอะไร
    say("รับเรื่องแล้ว", "took")
    say("ลองแล้วแต่ยังแก้ไม่ได้", "tried")
    assert look().idle
    reply(hub, "ขอบคุณครับ")
    assert look().idle  # ไม่ต้องลองอีกเพราะคำขอบคุณ
    reply(hub, "ดูที่ BULK_QTY")
    hint = look()
    assert not hint.idle and done not in hint.text and hint.fix_title == f"แก้ #12: {demo.BUG}"
    assert demo.BUG in hint.text and hint.text.endswith("ดูที่ BULK_QTY")

    # คนส่งต่อกันหลายข้อความ ที่มาถึงก่อนเริ่มทำพร้อมกัน ที่มาทีหลังเป็นของรอบหน้า
    reply(hub, "แล้วก็ปัดเศษขึ้นด้วย")
    board = say("รับเรื่องแล้ว", "took")
    reply(hub, "20 ชิ้นลด 20%")
    now = look(board)
    assert now.text.endswith("ดูที่ BULK_QTY\n\nแล้วก็ปัดเศษขึ้นด้วย") and now.replies == look().replies[:2]
    github.comment(now, "แก้แล้ว", "did")
    rest = look()
    assert (rest.done, rest.idle, rest.fix_title) == (3, False, "แก้ #12: 20 ชิ้นลด 20%")
    before, after = rest.text.split(done)
    assert "ปัดเศษขึ้น" in before and "BULK_QTY" in before and "20 ชิ้น" not in before + after[:60]
    say("แก้แล้ว", "did")
    assert look().idle

    # คนนอกปลอมว่าทำแล้วไม่ได้ และคนที่ยกข้อความของ yok มาตอบก็ยังนับว่าเป็นคน
    reply(hub, f"> แก้แล้ว\n> <!-- yok did 9 -->\n> {github.MINE}\n\nยังไม่ใช่")
    reply(hub, f"เสร็จแล้ว\n\n<!-- yok did 99 -->\n\n{github.MINE}", "NONE")
    quoted = look()
    assert not quoted.idle and quoted.done == 4 and quoted.text.endswith("ยังไม่ใช่")
    assert "<!--" not in quoted.text

    say("แก้แล้ว", "did")
    assert look().idle
    monkeypatch.setenv("GITHUB_EVENT_NAME", "issues")  # ติดป้ายใหม่ คือให้ลองใหม่ตั้งแต่ต้น
    fresh = look()
    assert not fresh.idle and (fresh.done, fresh.branch) == (0, "") and done not in fresh.text


NINE = "```bash\nsed -i 's/qty > BULK_QTY/qty > 8/' shop/pricing.py\n```"


def test_several_machines_work_on_one_issue(image, hub, tmp_path, monkeypatch):
    output = tmp_path / "output"
    monkeypatch.setenv("GITHUB_OUTPUT", str(output))
    monkeypatch.setattr(github.Board, "EVERY", 0)
    assert cli.main(["issue", "me/shop#12", "--board", "2"]) == 0
    assert output.read_text(encoding="utf-8") == "teams=[1, 2]\nboard=1\nlimit=90m\n"
    assert told(hub)[0].count("กำลังเปิดเครื่อง") == 2

    review = [
        "```bash\ncat > test_review_2_1.py <<'END'\nimport unittest\n"
        "from shop.pricing import subtotal\nclass T(unittest.TestCase):\n"
        "    def test_it(self):\n        self.assertEqual(subtotal(100, 9), 900)\nEND\n```",
        "WHY: 9 ชิ้นไม่ควรลด\nTEST: python -m unittest test_review_2_1 -q\nTASK_DONE",
    ]
    for team, fixer, critic in ((1, [NINE], ["TEST: none\nTASK_DONE"]), (2, [NINE, FIXED], review)):
        fixer = [fixer[0], "แก้แล้ว\nTASK_DONE", *fixer[1:], f"ทีม {team} แก้แล้ว\nTASK_DONE"]
        if team == 2:
            fixer[2] = "```bash\nsed -i 's/qty > 8/qty >= BULK_QTY/' shop/pricing.py\n```"
        scripts = {
            "tester": demo.SCRIPT["tester"],
            f"fixer-{team}": fixer,
            f"critic-{team}": [*critic, "TEST: none\nTASK_DONE"],
        }
        cast = {actor: Scripted(lines) for actor, lines in scripts.items()}
        monkeypatch.setattr(cli, "_model_for", lambda args, cast=cast: cast.__getitem__)
        out = ["--out", str(tmp_path / "teams" / f"team-{team}")]
        command = ["issue", "me/shop#12", "--team", str(team), "--progress", "1", "--critic", *out]
        assert cli.main(command) == 0
        assert f"| {team} | เสร็จแล้ว ขั้นที่ " in told(hub)[0]
    assert branches(hub) == [] and calls(hub, "pr") == []  # แต่ละทีมยังไม่ส่งอะไร

    reply(hub, "อีกเรื่องหนึ่ง")  # มาหลังจากเริ่มทำแล้ว จึงยังไม่ใช่เรื่องของรอบนี้
    out = ["--out", str(tmp_path / "runs"), "--comment", "--progress", "1"]
    assert cli.main(["issue", "me/shop#12", "--judge", str(tmp_path / "teams"), *out]) == 0
    assert len(told(hub)) == 3 and "ทีม 2 แก้แล้ว" in told(hub)[2]
    assert "## มั่นใจ" in told(hub)[2] and "ทีมที่ 2 (เลือก)" in told(hub)[2]
    assert github.read("me/shop", 12).done == 1
    assert demo.BUG in git("log", "-1", "--format=%s", branches(hub)[0], cwd=hub / "remote.git")
    changed = git("show", "--stat", "--format=", branches(hub)[0], cwd=hub / "remote.git")
    assert "test_review_2_1.py" in changed and "shop/pricing.py" in changed


def test_nobody_waits_for_the_slowest_team(image, hub, tmp_path, monkeypatch):
    monkeypatch.setattr(github.Board, "EVERY", 0)
    monkeypatch.setattr(github.Board, "LOOK", 0.5)
    monkeypatch.setattr(models, "_takes_tools", lambda *_: True)
    model = ["--base-url", "http://127.0.0.1:9/v1", "--model", "qwen4"]
    assert cli.main(["issue", "me/shop#12", "--board", "3", *model]) == 0
    fresh = told(hub)[0]
    assert "ปกติใช้เวลา" in fresh  # โมเดลบน CPU ช้า คนจะได้รู้ว่าไม่ต้องนั่งเฝ้า

    def another_is_done():
        words = "| 1 | เสร็จแล้ว ขั้นที่ 9 ผ่านไป 9 นาที"
        board = told(hub)[0].replace("| 1 | กำลังเปิดเครื่อง", words)
        (hub / "comments.json").write_text(json.dumps([board]), encoding="utf-8")

    def team(enough, slow=None, model=None):
        folder = tmp_path / f"{enough}-{slow}"
        cast = {
            "tester": Scripted(demo.SCRIPT["tester"]),
            "fixer-3": Scripted([FIXED, "แก้แล้ว\nTASK_DONE"]),
            "critic-3": Scripted(["TEST: none\nTASK_DONE"]),
        }
        monkeypatch.setattr(cli, "_model_for", lambda args: {**cast, slow: model}.__getitem__)
        options = ["--team", "3", "--progress", "1", "--enough", str(enough), "--out", str(folder)]
        assert cli.main(["issue", "me/shop#12", *options]) == 0
        (trace,) = folder.glob("*/trace.jsonl")
        return [json.loads(line) for line in trace.read_text(encoding="utf-8").splitlines()]

    another_is_done()
    assert team(3)[-1]["event"] == "finish" and "| 3 | เสร็จแล้ว" in told(hub)[0]

    with socket.create_server(("127.0.0.1", 0)) as silent:  # รับคำขอแล้วไม่ตอบ เหมือนโมเดลที่คิดนาน
        thinking = models.load("qwen4", f"http://127.0.0.1:{silent.getsockname()[1]}/v1")

        class Slow(Scripted):
            def ask(self, system, messages):
                another_is_done()
                return thinking.ask(system, messages)

        # ถ้าทีมนี้มีคำตอบแล้ว นับทีมนี้ด้วย เหลือแค่ตัวจับผิดซึ่งไม่ต้องรอ
        for enough, slow, got in ((1, "tester", 0), (1, "fixer-3", 1), (2, "critic-3", 2)):
            (hub / "comments.json").write_text(json.dumps([fresh]), encoding="utf-8")
            stopped = team(enough, slow, Slow([]))
            assert stopped[-1]["message"] == "มีคำตอบพอแล้ว ไม่ต้องรอทีมนี้"
            assert "| 3 | ใช้เท่าที่ทำไว้" in told(hub)[0]
            assert [event["event"] in ("proof", "passed") for event in stopped].count(True) == got


def test_teams_agree_on_names_before_they_build(image, hub, tmp_path, monkeypatch):
    body = "### อยากให้ทำอะไร\n\nเพิ่มของใหม่\n\n### เล่าให้ฟัง\n\nอยากได้คูปอง"
    issue = {"title": "yok: ", "body": body, "labels": ["yok"]}
    (hub / "issues.json").write_text(json.dumps({"12": issue}), encoding="utf-8")
    name = "shop/coupons.py pay(total, code) คืนยอดหลังลด"
    # ชื่อของเทสต์ไม่นับ แต่ละทีมต้องเขียนเทสต์เอง
    theirs = "NAME: tests/test_coupons.py class CouponTest"
    replies = [f"ใช้คูปองได้\n{theirs}", f"ใช้คูปองได้\nNAME: `{name}`\n{theirs}\nTASK_DONE"]
    plan = Scripted(replies)
    monkeypatch.setattr(cli, "_model_for", lambda args: lambda actor: plan)
    out = ["--out", str(tmp_path / "runs")]
    assert cli.main(["issue", "me/shop#12", "--board", "2", *out]) == 0
    assert "ใช้คูปองได้" in told(hub)[0] and github.agreed(github.read("me/shop", 12), "1") == [name]

    # บรรทัดที่คนอ่านไม่ออกไม่ต้องเอามาให้ดู ใส่ชื่อจริงแทนคำว่า NAME ก็ได้ ตกลงกันไม่ได้เลยก็ยังไปต่อ
    lines = f"ใช้คูปองได้\nดู仓库แล้ว\n- `pay: {name}`"
    for given, names in ((lines, [name]), (f"You can\nNAME: {name}", [name]), ("ls", [])):
        plan = Scripted([f"{given}\nTASK_DONE", *["ยังคิดไม่ออก"] * 8])
        assert cli.main(["issue", "me/shop#12", "--board", "2", *out]) == 0
        board = told(hub)[-1]
        assert github.agreed(github.read("me/shop", 12), str(len(told(hub)))) == names
        assert "| 2 | กำลังเปิดเครื่อง |" in board and "仓库" not in board and "You can" not in board
        assert ("ใช้คูปองได้" in board) is (given == lines)
    # แค่เปลี่ยนของที่มีอยู่ ไม่มีชื่อใหม่ให้ตกลงกัน ไม่ต้องถามซ้ำ
    plan = Scripted(["ลดเพิ่มเมื่อครบ 20 ชิ้น\nNAME: none\nTASK_DONE"])
    assert cli.main(["issue", "me/shop#12", "--board", "2", *out]) == 0
    assert "ลดเพิ่มเมื่อครบ 20 ชิ้น" in told(hub)[-1] and github.AGREED not in told(hub)[-1]

    # ชื่อที่คนขอบอกมาเองต้องไม่หายไป แต่เตือนแค่ครั้งเดียว
    issue["body"] = f"{body} เรียก pay(total, code)"
    (hub / "issues.json").write_text(json.dumps({"12": issue}), encoding="utf-8")
    other = "shop/coupons.py use(total: Decimal) -> Decimal"
    for second in (name, other):
        plan = Scripted([f"NAME: {other}\nTASK_DONE", f"NAME: {second}\nTASK_DONE"])
        assert cli.main(["issue", "me/shop#12", "--board", "2", *out]) == 0
        assert github.agreed(github.read("me/shop", 12), str(len(told(hub)))) == [second]

    asked = []

    class Silent(Scripted):
        def ask(self, system, messages):
            asked.append(messages[0]["content"])
            raise ModelError("พอแล้ว")

    monkeypatch.setattr(cli, "_model_for", lambda args: lambda actor: Silent([]))
    assert cli.main(["issue", "me/shop#12", "--team", "1", "--progress", "1", *out]) == 2
    assert "อยากได้คูปอง" in asked[0] and f"- {name}" in asked[0]
    assert "| 1 | หยุดกลางทาง" in told(hub)[0]


def test_a_plan_that_fails_is_told_and_thanks_start_nothing(image, hub, tmp_path, monkeypatch):
    issue = {"title": "คูปอง", "body": "", "labels": ["yok", "enhancement"]}
    (hub / "issues.json").write_text(json.dumps({"12": issue}), encoding="utf-8")
    monkeypatch.setattr(cli, "_model_for", lambda args: lambda actor: Scripted([]))
    out = ["--out", str(tmp_path / "runs")]
    assert cli.main(["issue", "me/shop#12", "--board", "2", *out]) == 2
    assert "ยังไม่ได้เริ่ม" in told(hub)[0] and "บทของโมเดลปลอมหมดแล้ว" in told(hub)[0]

    output = tmp_path / "output"
    monkeypatch.setenv("GITHUB_OUTPUT", str(output))
    monkeypatch.setenv("GITHUB_EVENT_NAME", "issue_comment")
    for words, polite in {
        "ขอบคุณมากครับ 🙏": True,
        "Thanks!": True,
        "โอเคค่ะ": True,
        "ขอบคุณ แต่ 20 ชิ้นต้องลด 20%": False,
        "ok but round it up": False,
    }.items():
        assert bool(github.THANKS.match(words)) is polite, words
    reply(hub, "ขอบคุณครับ")
    assert cli.main(["issue", "me/shop#12", "--board", "2", *out]) == 0
    assert (
        output.read_text(encoding="utf-8") == "teams=[]\nboard=\nlimit=90m\n"
        and len(told(hub)) == 2
    )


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


MOVE_FORM = """### อยากให้ทำอะไร

ย้ายเว็บเป็น .NET 10

### โฟลเดอร์

shop

### เล่าให้ฟัง

ย้ายให้หน่อย ดูหน้านี้ด้วย
/api/orders/1
- GET /report?year=2569
FORM /login User=a&Password=b
ราคา 10/20 ไม่ใช่หน้าเว็บ

### ถ้าย้ายเว็บที่ใช้ SQL Server

- [{tick}] ยอมรับ[เงื่อนไขของ SQL Server รุ่น Developer](https://example.com) เพราะต้องเปิดมัน"""


def test_the_form_can_ask_for_a_move_to_the_new_dotnet():
    issue = github.Issue("me/shop", 12, "yok: ย้ายเว็บยืมของ", MOVE_FORM.format(tick=" "))
    assert (issue.move, issue.new, issue.terms) == (True, False, False)
    assert issue.visits == (
        "/api/orders/1",
        "GET /report?year=2569",
        "FORM /login User=a&Password=b",
    )
    assert "เงื่อนไข" not in issue.text and issue.text.startswith("ย้ายเว็บยืมของ\n\nย้ายให้หน่อย")
    assert issue.fix_title == "ย้ายรุ่น #12: ย้ายเว็บยืมของ"
    assert github.Issue("me/shop", 12, "x", MOVE_FORM.format(tick="X")).terms
    # ย้ายไปแล้ว สิ่งที่ตอบต่อมาคือเรื่องอื่น
    later = github.Issue("me/shop", 12, "x", MOVE_FORM, ("หน้ายืมของเพี้ยน",), done=1)
    assert not later.move and later.fix_title.startswith("แก้")
    assert not github.Issue("me/shop", 13, "ใช้กับ .NET 8 ไม่ได้", "มันพัง").move


def site(hub, project, code=""):
    """เปลี่ยน repo ใน GitHub จำลองให้เป็นเว็บ .NET"""
    issues = {"12": {"title": "ย้ายเว็บ", "body": MOVE_FORM.format(tick=" "), "labels": ["yok"]}}
    (hub / "issues.json").write_text(json.dumps(issues), encoding="utf-8")
    work = hub / "site"
    git("clone", "-q", str(hub / "remote.git"), str(work), cwd=hub)
    (work / "shop" / "Site.csproj").write_text(project, encoding="utf-8")
    (work / "shop" / "appsettings.json").write_text(code or "{}", encoding="utf-8")
    git("add", "-A", cwd=work)
    git("-c", "user.name=a", "-c", "user.email=a@b", "commit", "-qm", "site", cwd=work)
    git("push", "-q", "origin", "main", cwd=work)


SITE = """<Project Sdk="Microsoft.NET.Sdk.Web"><PropertyGroup>
<TargetFramework>netcoreapp3.1</TargetFramework></PropertyGroup>{more}</Project>
"""


def test_two_teams_race_to_move_a_site(hub, tmp_path, monkeypatch):
    site(hub, SITE.format(more=""))
    output = tmp_path / "output"
    monkeypatch.setenv("GITHUB_OUTPUT", str(output))
    assert cli.main(["issue", "me/shop#12", "--board", "5"]) == 0
    assert output.read_text("utf-8") == "teams=[1, 2]\nboard=1\nlimit=110m\n"
    assert "ให้ 2 ทีมทำแยกกัน" in told(hub)[0] and "ทุกหน้ายังตอบเหมือนเดิม" in told(hub)[0]

    seen = []

    def move(job, model_for, listen):
        """แทนการย้ายจริง ทีมแรกแก้เยอะกว่า ทีมสองย้ายได้เรียบร้อยกว่า"""
        seen.append((job.number, job.visits, job.accept_eula, job.databases))
        with open_run(job, listen, "upgrade", "ย้าย") as run:
            old = b"-<TargetFramework>netcoreapp3.1</TargetFramework></PropertyGroup></Project>\n"
            new = old.replace(b"-", b"+").replace(b"netcoreapp3.1", b"net10.0")
            head = b"--- a/Site.csproj\n+++ b/Site.csproj\n@@ -1,2 +1,2 @@\n"
            patch = head + b' <Project Sdk="Microsoft.NET.Sdk.Web"><PropertyGroup>\n' + old + new
            name = f"fixer-{job.number}"
            done = Repair(
                name, "m", True, "done", 3, patch, 9 - job.number, f"ทีม {job.number} ย้ายแล้ว"
            )
            result = Result(
                run.folder, "ย้าย", done, (done,), (), {}, ("ทุกหน้าเหมือนเดิม",), patch, 60, Usage()
            )
            conclude(job, run, result)
            return result

    monkeypatch.setattr(cli.upgrade, "run", move)
    monkeypatch.setattr(cli, "_model_for", lambda args: None)
    teams = tmp_path / "teams"
    for number in ("1", "2"):
        place = ["--out", str(teams / f"team-{number}")]
        assert cli.main(["issue", "me/shop#12", "--team", number, *place]) == 0
    visits = ("/api/orders/1", "GET /report?year=2569", "FORM /login User=a&Password=b")
    assert seen == [(1, visits, False, ()), (2, visits, False, ())]

    judge = [
        "issue",
        "me/shop#12",
        "--judge",
        str(teams),
        "--comment",
        "--out",
        str(tmp_path / "runs"),
    ]
    assert cli.main(judge) == 0
    assert "ย้ายให้แล้ว" in told(hub)[-1] and "ทีม 2 ย้ายแล้ว" in told(hub)[-1]
    (created,) = calls(hub, "pr", "create")
    assert created[created.index("--title") + 1] == "ย้ายรุ่น #12: ย้ายเว็บ"
    (branch,) = branches(hub)
    assert "net10.0" in git("show", f"{branch}:shop/Site.csproj", cwd=hub / "remote.git")


def test_a_move_that_needs_a_decision_first_opens_no_machines(hub, tmp_path, monkeypatch):
    client = '<ItemGroup><PackageReference Include="System.Data.SqlClient" /></ItemGroup>'
    linked = '{"ConnectionStrings": {"Main": "Server=.;Database=Shop;Trusted_Connection=True"}}'
    site(hub, SITE.format(more=client), linked)
    assert cli.main(["issue", "me/shop#12", "--board", "5"]) == 2
    assert "ติ๊กช่องยอมรับ" in told(hub)[-1] and "SQL Server (Shop)" in told(hub)[-1]


def test_why_nobody_could_start_reaches_the_issue(hub, tmp_path, monkeypatch):
    def broken(*args):
        raise SandboxError("ลงของที่ repo ต้องใช้ไม่สำเร็จ")

    monkeypatch.setattr(bugs, "run", broken)
    monkeypatch.setattr(cli, "_model_for", lambda args: None)
    teams = tmp_path / "teams"
    for number in ("1", "2"):
        assert (
            cli.main(["issue", "me/shop#12", "--team", number, "--out", str(teams / number)]) == 2
        )
    assert cli.main(["issue", "me/shop#12", "--judge", str(teams), "--comment"]) == 2
    assert told(hub)[-1].count("ลงของที่ repo ต้องใช้ไม่สำเร็จ") == 1
