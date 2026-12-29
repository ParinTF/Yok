"""หลายทีมทำงานเดียวกัน แล้วสอบไขว้ รันกับ Docker จริงแต่ใช้คำตอบที่เขียนเตรียมไว้"""

import json
import shutil

import pytest

from yok import demo, teams
from yok.bugs import BugJob
from yok.models import ModelError, Scripted
from yok.report import objections
from yok.session import JobError, apply

RIGHT = "```bash\nsed -i 's/qty > BULK/qty >= BULK/' shop/pricing.py\n```"
SLOPPY = "```bash\nsed -i 's/qty > BULK_QTY/qty > 8/' shop/pricing.py\n```"
LONG = "```bash\nsed -i 's/qty > BULK_QTY/qty + 1 > BULK_QTY/; 1i # note' shop/pricing.py\n```"


def checks(name, *pairs):
    """คำตอบของคนเขียนเทสต์ ที่เช็กว่าซื้อกี่ชิ้นต้องได้ราคาเท่าไร"""
    lines = "\n".join(
        f"        self.assertEqual(subtotal(100, {qty}), {price})" for qty, price in pairs
    )
    write = (
        f"```bash\ncat > tests/{name}.py <<'END'\nimport unittest\n"
        "from shop.pricing import subtotal\nclass T(unittest.TestCase):\n"
        f"    def test_it(self):\n{lines}\nEND\n```"
    )
    run = f"TEST: python -m unittest tests.{name} -q"
    ready = f"ดู {name}\n{run}\nSUITE: python -m unittest -q\nTASK_DONE"
    return [write, ready, ready]  # พอถูกถามต่อว่ายังขาดอะไร ก็ยืนยันอันเดิม


def script(tests, fix, number, *review):
    return {
        "tester": tests,
        f"fixer-{number}": [fix, f"ทีม {number} แก้แล้ว\nTASK_DONE", "ยืนยัน\nTASK_DONE"],
        f"critic-{number}": review or ["TEST: none\nTASK_DONE"],
    }


@pytest.fixture
def play(shop, tmp_path, image):
    """ให้แต่ละทีมเล่นตามบทของตัวเอง แล้วคืนผลกับทุกเหตุการณ์"""

    def start(*scripts, **options):
        events, turn = [], iter(scripts)
        models, again = {}, []

        def model_for(actor):
            if actor == "tester" and again:  # คนแก้เถียงว่าเทสต์ผิด
                return Scripted(again.pop())
            if actor == "tester":  # ทีละทีม ทีมใหม่เริ่มที่คนเขียนเทสต์เสมอ
                cast = next(turn)
                if isinstance(cast, Exception):
                    raise cast
                again.extend([cast.pop("again")] if "again" in cast else [])
                models.update({name: Scripted(lines) for name, lines in cast.items()})
            return models[actor]

        job = BugJob(repo=shop, bug=demo.BUG, protect=("tests",), out=tmp_path / "runs", **options)
        return teams.run(job, len(scripts), 1, model_for, events.append), events

    return start


def test_picks_the_answer_that_passes_the_tests_of_every_team(play, shop):
    result, events = play(
        script(checks("test_a", (10, 900)), SLOPPY, 1),
        script(checks("test_b", (10, 900)), LONG, 2),
        # มีทีมเดียวที่เช็กว่า 9 ชิ้นต้องไม่ลด
        script(checks("test_c", (10, 900), (9, 900)), RIGHT, 3),
    )
    assert result.winner.actor == "team-3" and result.winner.summary == "ทีม 3 แก้แล้ว"
    assert result.cross.sure and (result.cross.teams, result.cross.passed) == (3, 3)
    assert [row["passed"] for row in events if row["event"] == "row"] == [
        [True, True, True],  # เทสต์เดิมของ repo
        [True, True, True],
        [True, True, True],
        [False, True, True],
    ]
    assert result.missed == {"team-1": ["ดู test_c"]}
    patch = result.patch.decode()
    assert "test_c.py" in patch and "test_a.py" not in patch and "qty >= BULK_QTY" in patch
    report = (result.folder / "report.md").read_text(encoding="utf-8")
    assert "## มั่นใจ" in report and "ทีมที่ 3 (เลือก)" in report
    assert json.loads((result.folder / "summary.json").read_text(encoding="utf-8"))["sure"] is True
    apply(result.folder)
    assert "qty >= BULK_QTY" in (shop / "shop" / "pricing.py").read_text(encoding="utf-8")


def test_a_test_that_not_even_its_own_team_can_pass_does_not_count(play):
    result, events = play(
        script(checks("test_a", (10, 900)), RIGHT, 1),
        script(checks("test_a", (10, 900), (9, 900)), RIGHT, 2),
        # ทีมนี้คิดเลขผิด และไม่มีทางแก้โค้ดให้ตรงกับที่ตัวเองคิด
        script(checks("test_c", (10, 950)), "```bash\ntrue\n```", 3),
        max_steps=2,
    )
    assert result.winner and result.cross.sure and result.cross.against == ()
    assert [(void.proof.note, void.answer) for void in result.cross.void] == [("ดู test_c", "")]
    report = (result.folder / "report.md").read_text(encoding="utf-8")
    assert "## มั่นใจ" in report and "ผ่านเทสต์ทั้ง 2 อัน" in report
    assert "ไม่นับเทสต์ 1 อัน" in report and "- ดู test_c" in report  # แต่คนยังได้เห็นว่ามีคนคิดไม่ตรง
    assert "| ทีมที่ 3 | บทที่เตรียมไว้ | แก้ไม่สำเร็จ |" in report
    (void,) = [event["tests"] for event in events if event["event"] == "void"]
    assert list(void.values()) == [teams.NOBODY]
    story = [(e["actor"], e["event"]) for e in events if e.get("team") == 3]
    assert ("tester-3", "proof") in story and story[-1] == ("fixer-3", "end")


def test_one_team_that_misunderstood_does_not_win_with_its_own_test(play):
    """แต่ละทีมผ่านเทสต์ของตัวเองเสมอ ถ้านับแค่เทสต์ที่ผ่าน ทีมที่เข้าใจผิดอยู่ทีมเดียวจะชนะ"""
    more = "s/^    return total/    return 2500 if qty == 30 else total/"
    odd = RIGHT.replace("sed -i '", f"sed -i '{more}; ")
    result, events = play(
        script(checks("test_a", (10, 900)), RIGHT, 1),
        script(checks("test_b", (10, 900), (30, 2500)), odd, 2),
        script(checks("test_c", (10, 900)), RIGHT, 3),
    )
    passed = [row["passed"] for row in events if row["event"] == "row"]
    assert passed == [[True] * 3, [True] * 3, [False, True, False], [True] * 3]
    assert result.winner.actor == "team-1" and not result.cross.sure
    assert [test.note for test in result.cross.against] == ["ดู test_b"]
    report = (result.folder / "report.md").read_text(encoding="utf-8")
    assert "## ยังไม่มั่นใจ" in report and "ผ่าน 2 จาก 3 เทสต์" in report and "- ดู test_b" in report
    assert events[-1]["event"] == "finish" and events[-1]["sure"] is False


def test_what_only_one_team_changed_is_not_overlooked(play, shop, tmp_path):
    for name in ("tax", "stock"):
        (shop / "shop" / f"{name}.py").write_text("RATE = 7\n", encoding="utf-8")
    also = RIGHT.replace("\n```", "\necho '# ปัดขึ้น' >> shop/{}.py\n```")
    small = script(checks("test_a", (10, 900)), RIGHT, 1)
    result, _ = play(small, script(checks("test_b", (10, 900)), also.format("tax"), 2))
    assert result.winner.actor == "team-2" and result.cross.sure
    # ทีม 2 ยังตรวจไม่จบ แต่ทีม 1 ที่ได้คำตอบแบบเดียวกันตรวจจบแล้ว
    job = BugJob(repo=shop, bug=demo.BUG, protect=("tests",), out=tmp_path / "judge")
    result = teams.judge(job, machines(result, tmp_path, 2, "claim"), lambda event: None)
    assert result.winner.actor == "team-2" and result.cross.sure

    result, events = play(
        script(checks("test_a", (10, 900)), also.format("tax"), 1),
        script(checks("test_b", (10, 900)), also.format("stock"), 2),
    )
    (doubt,) = result.cross.doubts
    assert not result.cross.sure and events[-1]["doubts"] == [doubt]
    assert "ทีมอื่นแก้ `shop/tax.py` ด้วย" in doubt or "ทีมอื่นแก้ `shop/stock.py` ด้วย" in doubt
    assert f"- {doubt}" in (result.folder / "report.md").read_text(encoding="utf-8")


def test_an_answer_is_not_lost_because_its_own_test_is_wrong(play):
    nothing = "```bash\ntrue\n```"
    result, events = play(
        script(checks("test_a", (10, 900)), SLOPPY, 1),
        # แก้ถูก แต่เทสต์ของทีมตัวเองคิดราคาผิด เลยไม่มีวันผ่าน
        script(checks("test_b", (10, 950)), RIGHT, 2),
        script(checks("test_c", (10, 900), (9, 900)), nothing, 3),
        max_steps=2,
    )
    assert result.winner.actor == "team-2" and result.winner.summary == "ทีม 2 แก้แล้ว"
    assert [void.proof.note for void in result.cross.void] == ["ดู test_b"]
    assert not result.cross.sure and result.cross.doubts  # ยังไม่มีใครตรวจคำตอบนี้จนจบ
    assert "qty >= BULK_QTY" in result.patch.decode() and "test_c.py" in result.patch.decode()

    breaks = "```bash\nsed -i 's/unit_price \\* qty/900/' shop/pricing.py\n```"
    result, _ = play(
        script(checks("test_d", (10, 900)), breaks, 1),
        script(checks("test_e", (10, 900)), nothing, 2),
        max_steps=2,
    )
    assert result.winner is None and events[-1]["solved"]
    report = (result.folder / "report.md").read_text(encoding="utf-8")
    assert "ไม่มีคำตอบไหนผ่าน เทสต์เดิมของ repo `python -m unittest -q`" in report


def test_says_what_the_teams_were_stuck_on(play):
    """คนที่รออยู่ต้องได้รู้ว่าติดตรงไหน ไม่ใช่แค่ว่าทำไม่ได้"""
    result, _ = play(changes_a_rule(1), changes_a_rule(2), max_steps=2)
    assert result.winner is None and objections(result) == [
        "ไม่มีคำตอบไหนผ่าน เทสต์เดิมของ repo `python -m unittest -q`",
        "คนแก้บอกว่าเทสต์ผิด: เทสต์เดิมยังบอกว่า 1800",
    ]


def test_a_test_that_its_own_team_calls_wrong_holds_nobody_up(play):
    def reviewed(name, fix, number, price, answer):
        """ตัวจับผิดเจอจริงว่า 9 ชิ้นก็ได้ลด แต่คิดราคาที่ควรได้มาเป็น price"""
        write, last, _ = checks(name, (9, price))
        case = last.replace(f"ดู {name}", f"WHY: 9 ชิ้นไม่ควรลด ({number})").partition("\nSUITE")[0]
        cast = script(
            checks(f"test_{number}", (10, 900)), SLOPPY, number, write, case + "\nTASK_DONE"
        )
        cast[f"fixer-{number}"] = [SLOPPY, "ลองดู\nTASK_DONE", fix, answer]
        return cast

    right = "```bash\nsed -i 's/qty > 8/qty >= BULK_QTY/' shop/pricing.py\n```"
    wrong = "9 ชิ้นราคา 900 ไม่ใช่ 950"
    result, events = play(
        reviewed("test_review_1_1", right, 1, 900, "แก้แล้ว\nTASK_DONE"),
        reviewed("test_review_2_1", right, 2, 950, f"แก้แล้ว\nDISPUTE: {wrong}\nTASK_DONE"),
        critic_rounds=1,
    )
    assert [row["passed"] for row in events if row["event"] == "row"][-1] == [False, False]
    assert result.cross.sure and result.cross.against == () and result.missed == {}
    (void,) = result.cross.void
    assert (void.proof.note, void.answer) == ("9 ชิ้นไม่ควรลด (2)", wrong)
    report = (result.folder / "report.md").read_text(encoding="utf-8")
    assert "ไม่นับเทสต์ 1 อัน" in report and wrong in report
    assert (
        "test_review_1_1" in result.patch.decode()
        and "test_review_2_1" not in result.patch.decode()
    )


def test_a_team_that_got_stuck_on_its_own_wrong_test(play):
    """เทสต์ที่ทีมเองก็ทำให้ผ่านไม่ได้ไม่นับ และคำตอบที่ทีมของมันตรวจไม่จบมาทีหลัง แม้จะแก้น้อยกว่า"""
    right, tests = "10 ชิ้นต้องได้ 900", checks("test_b", (10, 950))
    stuck = script(tests, RIGHT, 2) | {"again": tests[1:]}  # คนเขียนเทสต์ยืนยันอันเดิม
    stuck["fixer-2"] = [RIGHT, f"แก้แล้ว\nDISPUTE: {right}\nTASK_DONE"]
    result, _ = play(
        script(checks("test_a", (10, 900)), LONG, 1),
        stuck,
        script(checks("test_c", (10, 900)), LONG, 3),
        max_steps=2,
    )
    assert result.winner.actor == "team-1" and result.cross.sure and result.cross.tests == 2
    assert [(void.proof.note, void.answer) for void in result.cross.void] == [("ดู test_b", right)]


TIER = "s/1 - BULK_DISCOUNT/1 - (0.2 if qty >= 20 else BULK_DISCOUNT)/"


def changes_a_rule(number, *corrected):
    """ทีมที่ลด 20% เมื่อครบ 20 ชิ้น ซึ่งขัดกับเทสต์เดิม corrected คือสิ่งที่คนเขียนเทสต์ทำเมื่อคนแก้ท้วง"""
    tests = checks(f"test_{number}", (20, 1600))
    fix = f"```bash\nsed -i '{TIER}' shop/pricing.py\n```"
    cast = script(tests, fix, number)
    cast[f"fixer-{number}"][1] = "ลดเพิ่มแล้ว\nDISPUTE: เทสต์เดิมยังบอกว่า 1800\nTASK_DONE"
    return cast | {"again": [*corrected, tests[1]]}


def correct(price):
    return f"```bash\nsed -i 's/20), 1800)/20), {price}/' tests/test_pricing.py\n```"


def test_teams_that_correct_the_same_old_test_agree(play, shop):
    result, events = play(
        changes_a_rule(1, correct("1600)")),
        changes_a_rule(2, correct("2000 - 400)")),
        changes_a_rule(3),  # คนเขียนเทสต์ไม่ยอมแก้เทสต์เดิม ทีมนี้จึงทำไม่จบ แต่คำตอบถูก
        max_steps=2,
    )
    old = [e["passed"] for e in events if e["event"] == "row"][:3]
    assert old == [[False] * 3, [True] * 3, [True] * 3]  # ของที่ยังไม่แก้ กับที่แต่ละทีมแก้
    (void,) = [event for event in events if event["event"] == "void"]
    assert list(void["tests"]) == [0]
    assert result.winner.actor in ("team-1", "team-2") and result.cross.sure
    assert (result.cross.teams, result.cross.tests, result.cross.void) == (3, 5, ())
    patch = result.patch.decode()
    assert patch.count("+++ b/tests/test_pricing.py") == 1 and "1800)" in patch
    report = (result.folder / "report.md").read_text(encoding="utf-8")
    assert "**ระวัง** แก้เทสต์เดิม `tests/test_pricing.py` ด้วย" in report
    apply(result.folder)
    assert "1800" not in (shop / "tests" / "test_pricing.py").read_text(encoding="utf-8")


def test_another_correction_of_the_same_old_test_counts_once(play):
    other = changes_a_rule(3, correct("1500)"))
    other["tester"] = checks("test_3", (20, 1500))
    other["fixer-3"][0] = other["fixer-3"][0].replace("0.2 if", "0.25 if")
    result, events = play(
        changes_a_rule(1, correct("1600)")), changes_a_rule(2, correct("2000 - 400)")), other
    )
    assert result.winner.actor in ("team-1", "team-2") and not result.cross.sure
    assert [test.note for test in result.cross.against] == ["ดู test_3"]
    (void,) = [event["tests"] for event in events if event["event"] == "void"]
    assert list(void) == [0, 3] and "ไปอีกแบบ" in void[3]


def test_one_team_cannot_declare_an_old_test_outdated_alone(play):
    result, _ = play(
        changes_a_rule(1, correct("1600)")),
        script(checks("test_b", (10, 900)), RIGHT, 2),
        script(checks("test_c", (10, 900)), RIGHT, 3),
    )
    assert result.winner.actor == "team-2" and not result.cross.sure
    assert "tests/test_pricing.py" not in result.patch.decode()
    against = [test.note for test in result.cross.against]
    assert against[0].endswith("ที่ทีม 1 แก้ให้ตรงกับที่ขอ") and against[1:] == ["ดู test_1"]


def test_one_team_alone_is_never_sure(play):
    def nothing(number):
        return {"tester": ["```bash\ntrue\n```"] * 2, f"fixer-{number}": []}

    result, events = play(
        ModelError("ต่อไม่ได้"),
        nothing(2),
        script(checks("test_c", (10, 900)), RIGHT, 3),
        max_steps=2,
    )
    assert result.winner.actor == "team-3" and not result.cross.sure
    assert "มีทีมเดียวที่ทำทัน" in (result.folder / "report.md").read_text(encoding="utf-8")
    stopped = [(event["actor"], event["message"]) for event in events if event["event"] == "error"]
    assert [actor for actor, _ in stopped] == ["fixer-1", "fixer-2"]
    assert stopped[0][1] == "ต่อไม่ได้"

    with pytest.raises(JobError, match="เขียนเทสต์ที่จับบั๊กนี้ไม่ได้"):
        play(nothing(1), nothing(2), max_steps=2)


def machines(result, place, stopped, event):
    """งานของแต่ละทีมเหมือนมาจากคนละเครื่อง เครื่องของทีม stopped ถูกปิดทันทีหลัง event"""
    folders = {}
    for team in (result.folder / "teams").iterdir():
        folders[int(team.name)] = shutil.copytree(team, place / f"machine-{team.name}")
    trace = folders[stopped] / "trace.jsonl"
    lines = trace.read_text(encoding="utf-8").splitlines(keepends=True)
    cut = next(at for at, line in enumerate(lines) if f'"event": "{event}"' in line)
    trace.write_text("".join(lines[: cut + 1]), encoding="utf-8")
    return dict(sorted(folders.items()))


def test_a_team_that_ran_out_of_time_still_counts(play, shop, tmp_path):
    result, _ = play(
        script(checks("test_a", (10, 900)), SLOPPY, 1),
        script(checks("test_b", (10, 900), (9, 900)), RIGHT, 2),
        critic_rounds=1,
    )
    folders = machines(result, tmp_path, 2, "passed")  # ปิดตอนตัวจับผิดกำลังทำงาน

    told = []
    job = BugJob(repo=shop, bug=demo.BUG, protect=("tests",), out=tmp_path / "judge")
    again = teams.judge(job, folders, told.append)
    assert again.winner.actor == "team-2" and again.cross.passed == again.cross.tests == 2
    assert not again.cross.sure and "ตรวจจนจบ" in again.cross.doubts[0]
    assert "qty >= BULK_QTY" in again.patch.decode()
    # หน้าเว็บเล่นย้อนหลังได้ครบทุกทีม เวลาต้องไม่ย้อนกลับ
    times = [event["t"] for event in told if event["event"] != "preparing"]
    assert times == sorted(times) and {event.get("team") for event in told} == {None, 1, 2}
    assert not teams.judge(job, {2: folders[2]}, told.append).cross.sure
