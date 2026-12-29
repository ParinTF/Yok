"""งานเต็มตั้งแต่ต้นจนใส่ลงไฟล์จริง รันกับ Docker จริงแต่ใช้คำตอบที่เขียนเตรียมไว้"""

import json
import subprocess
import sys

import pytest

from yok import demo
from yok.bugs import BugJob, run
from yok.cli import main
from yok.models import ModelError, Scripted
from yok.session import JobError, apply, latest

SUITE = "python -m unittest -q"
FIXED = "```bash\nsed -i 's/qty > BULK/qty >= BULK/' shop/pricing.py\n```"


def quiet(event):
    pass


def yes(proof):
    return ""


def price(shop, qty):
    code = f"from shop.pricing import subtotal; print(subtotal(100, {qty}))"
    done = subprocess.run([sys.executable, "-B", "-c", code], cwd=shop, capture_output=True)
    return float(done.stdout)


@pytest.fixture(scope="module")
def played(image, tmp_path_factory):
    """เล่นเดโมหนึ่งรอบ แล้วให้หลายเทสต์ใช้ผลร่วมกัน"""
    out = tmp_path_factory.mktemp("runs")
    cast = demo.cast
    demo.cast = lambda: cast(pace=0)
    try:
        assert main(["demo", "--out", str(out)]) == 0
    finally:
        demo.cast = cast
    return out


def test_demo_picks_the_smallest_fix_and_keeps_the_critics_test(played):
    folder = latest(played)
    summary = json.loads((folder / "summary.json").read_text(encoding="utf-8"))
    assert summary["winner"] == "fixer-2"
    assert [(r["lines"], r["caught"]) for r in summary["racers"]] == [(2, 1), (2, 0), (12, 0)]
    patch = (folder / "patch.diff").read_text(encoding="utf-8")
    assert "test_ten_pieces.py" in patch and "test_review_1_1.py" in patch
    report = (folder / "report.md").read_text(encoding="utf-8")
    assert demo.BUG in report and "ซื้อ 9 ชิ้นก็ได้ส่วนลดไปด้วย" in report and "(ชนะ)" in report


def test_demo_result_can_be_applied_and_checked_by_hand(played):
    shop = played / "demo-buggy-shop"
    assert price(shop, 10) == 1000
    assert main(["apply", "--out", str(played)]) == 0
    assert (price(shop, 9), price(shop, 10)) == (900, 900)
    done = subprocess.run([sys.executable, "-B", "-m", "unittest", "-q"], cwd=shop)
    assert done.returncode == 0
    assert price(demo.REPO, 10) == 1000  # ต้นฉบับในโปรเจคต้องยังมีบั๊กอยู่ ไว้เล่นเดโมใหม่


def test_failing_suite_goes_straight_to_fixing(image, shop, tmp_path):
    # repo ซ้อนอยู่ใน git อีกตัว ซึ่งเป็นกรณีที่ git apply เคยข้ามไฟล์ไปเงียบๆ
    subprocess.run(["git", "init", "-q", str(shop.parent)], check=True)
    test = shop / "tests" / "test_pricing.py"
    text = test.read_text(encoding="utf-8").replace("100, 20), 1800", "100, 10), 900")
    test.write_text(text, encoding="utf-8")
    job = BugJob(repo=shop, test=SUITE, out=tmp_path / "runs")
    result = run(job, lambda actor: Scripted([FIXED, "แก้แล้ว\nTASK_DONE"]), yes, quiet)
    assert result.winner.summary == "แก้แล้ว" and "เพิ่มเทสต์" not in "".join(result.evidence)
    assert price(shop, 10) == 1000
    apply(result.folder)
    assert price(shop, 10) == 900


def test_says_when_the_old_tests_cannot_be_trusted(image, shop, tmp_path):
    tester = [
        demo.SCRIPT["tester"][1],
        *["TEST: python -m unittest tests.test_ten_pieces -q\nSUITE: false\nTASK_DONE"] * 2,
    ]
    scripts = {"tester": tester, "fixer-1": [FIXED, "TASK_DONE"]}
    job = BugJob(repo=shop, bug=demo.BUG, out=tmp_path / "runs")
    result = run(job, lambda actor: Scripted(scripts[actor]), yes, quiet)
    assert result.winner and "`false` ผ่าน" not in "".join(result.evidence)
    assert "`false` ล้มอยู่ก่อนแล้ว" in (result.folder / "report.md").read_text(encoding="utf-8")


TEST = """```bash
cat > tests/test_ten.py <<'EOF'
import unittest
from shop.pricing import subtotal
class TenTest(unittest.TestCase):
    def test_discount(self):
        self.assertEqual(subtotal(100, 10), 900)
{more}
EOF
```"""
READY = "ลด 10% เมื่อครบ 10 ชิ้น\nTEST: python -m unittest tests.test_ten -q\nSUITE: none\nTASK_DONE"
WRONG = "        self.assertEqual(subtotal(100, 5), 450)"
OBJECT = "แก้แล้ว\nDISPUTE: 5 ชิ้นยังไม่ถึงเกณฑ์ ต้องไม่ลด\nTASK_DONE"


def play(shop, out, *testers, fixer):
    """เล่นทั้งงาน testers คือคำตอบของคนเขียนเทสต์แต่ละครั้งที่ถูกเรียก"""
    turns, asked, events = iter(testers), [], []

    def model_for(actor):
        if actor != "tester":
            return Scripted(fixer)
        replies = next(turns)
        return Scripted([*replies, replies[-1]])  # ถูกถามต่อว่ายังขาดอะไร ก็ยืนยันอันเดิม

    def approve(proof):
        asked.append(proof)
        return ""

    job = BugJob(repo=shop, bug=demo.BUG, protect=("tests",), out=out)
    return run(job, model_for, approve, events.append), asked, events


def test_a_wrong_test_goes_back_to_its_writer(image, shop, tmp_path):
    # คนแก้เห็นว่าเทสต์ผิด แต่ห้ามแตะเทสต์เอง ถ้าไม่มีใครฟังก็ต้องแก้โค้ดให้ผิดตาม
    first = [TEST.format(more=WRONG), READY]
    second = [TEST.format(more=""), READY]
    fixer = [FIXED, OBJECT, "```bash\ncat tests/test_ten.py\n```", "แก้แล้ว\nTASK_DONE"]
    result, asked, events = play(shop, tmp_path / "runs", first, second, fixer=fixer)
    assert result.winner.steps == 2  # พอเทสต์ถูกแก้ งานที่ส่งไว้ก็ผ่านเลย
    assert result.winner.ignored == () and result.winner.objection == ""
    assert len(asked) == 2  # คนต้องได้ดูเทสต์ใหม่ด้วย
    heard = [event for event in events if event["event"] in ("appeal", "appealed")]
    assert [event["event"] for event in heard] == ["appeal", "appealed"] and heard[1]["changed"]
    patch = result.patch.decode()
    assert "subtotal(100, 10), 900" in patch and "450" not in patch
    assert "เทสต์ถูกแก้ระหว่างทาง" in (result.folder / "report.md").read_text(encoding="utf-8")


def test_a_right_test_stays_and_the_argument_is_shown(image, shop, tmp_path):
    first = [TEST.format(more=""), READY]
    insist = "ทำครบแล้ว\nDISPUTE: ลดเมื่อเกิน 10 ชิ้นถูกแล้ว\nTASK_DONE"
    confirmed = "ลด 10% เมื่อครบ 10 ชิ้น\nTASK_DONE"  # ไม่ได้บอกคำสั่งซ้ำ แปลว่าใช้คำสั่งเดิม
    result, asked, events = play(
        shop, tmp_path / "runs", first, [confirmed], [READY], fixer=[insist] * 5
    )
    told = [event["output"] for event in events if event["event"] == "verify" and event["claimed"]]
    assert "says that the test is right. ลด 10% เมื่อครบ 10 ชิ้น" in told[3]
    assert not result.winner and len(asked) == 1
    assert sum(event["event"] == "appeal" for event in events) == 2  # ไม่ถามซ้ำไปเรื่อยๆ
    report = (result.folder / "report.md").read_text(encoding="utf-8")
    assert "คนแก้บอกว่าเทสต์ผิด: ลดเมื่อเกิน 10 ชิ้นถูกแล้ว" in report


def test_a_test_with_two_mistakes_needs_one_objection(image, shop, tmp_path):
    """คนเขียนเทสต์ได้ลองเทสต์ที่แก้แล้วกับงานของคนแก้ จึงเห็นที่ผิดที่เหลือเอง"""
    also = "        self.assertEqual(subtotal(100, 3), 270)"
    first = [TEST.format(more=f"{WRONG}\n{also}"), READY]
    second = [TEST.format(more=also), READY, TEST.format(more=""), READY]
    result, asked, events = play(shop, tmp_path / "runs", first, second, fixer=[FIXED, OBJECT])
    assert result.winner.steps == 2 and "270" not in result.patch.decode()
    assert len(asked) == 2 and sum(event["event"] == "appeal" for event in events) == 1
    back = [e["output"] for e in events if e["event"] == "verify" and e["actor"] == "tester"]
    assert "for another reason" in back[2] and "300" in back[2]


def test_a_wrong_command_is_corrected_too(image, shop, tmp_path):
    first = [TEST.format(more=""), READY.replace("-q\n", "-q && false\n", 1)]
    fixer = [FIXED, "แก้แล้ว\nDISPUTE: คำสั่งลงท้ายด้วย false เลยล้มทุกครั้ง\nTASK_DONE"]
    result, asked, events = play(shop, tmp_path / "runs", first, [READY], fixer=fixer)
    assert result.winner and [proof.command[-5:] for proof in asked] == ["false", "en -q"]
    assert [event["changed"] for event in events if event["event"] == "appealed"] == [True]


TWENTY = TEST.replace("test_ten", "test_twenty").replace("100, 10), 900", "100, 20), 1600")
TWENTY_READY = (
    f"20 ชิ้นลด 20%\nTEST: python -m unittest tests.test_twenty -q\nSUITE: {SUITE}\nTASK_DONE"
)
TIER = "s/1 - BULK_DISCOUNT/1 - (0.2 if qty >= 20 else BULK_DISCOUNT)/"
OLD_SAYS = "tests/test_pricing.py ยังบอกว่า 20 ชิ้นต้องได้ 1800"


def test_an_old_test_that_says_the_opposite_is_corrected(image, shop, tmp_path):
    """คำขอที่เปลี่ยนสิ่งที่มีเทสต์คุมอยู่ ไม่มีทางผ่านทั้งเทสต์ใหม่และเทสต์เดิม"""
    outdated = "```bash\nsed -i 's/100, 20), 1800/100, 20), 1600/' tests/test_pricing.py\n```"
    # คนแก้ลองแก้เทสต์เดิมในเครื่องตัวเองไปแล้วด้วย ซึ่งไม่นับ และต้องไม่ขวางของที่ถูก
    meddled = "sed -i '/1800/d' tests/test_pricing.py"
    fixer = [
        f"```bash\nsed -i '{TIER}' shop/pricing.py; {meddled}\n```",
        f"ลดเพิ่มแล้ว\nDISPUTE: {OLD_SAYS}\nTASK_DONE",
    ]
    first, second = [TWENTY.format(more=""), TWENTY_READY], [outdated, TWENTY_READY]
    result, asked, _ = play(shop, tmp_path / "runs", first, second, fixer=fixer)
    assert result.winner.steps == 2 and not asked[0].edits
    assert (
        asked[1].files == ("tests/test_twenty.py",) and b"tests/test_pricing.py" in asked[1].edits
    )
    report = (result.folder / "report.md").read_text(encoding="utf-8")
    assert "**ระวัง** แก้เทสต์เดิม `tests/test_pricing.py` ด้วย" in report and OLD_SAYS in report
    apply(result.folder)
    assert price(shop, 20) == 1600
    assert "subtotal(100, 20), 1600" in (shop / "tests/test_pricing.py").read_text(encoding="utf-8")
    done = subprocess.run([sys.executable, "-B", "-m", "unittest", "-q"], cwd=shop)
    assert done.returncode == 0


def test_one_racer_breaking_down_does_not_stop_the_race(image, shop, tmp_path):
    def model_for(actor):
        if actor == "fixer-1":
            raise ModelError("429")
        return Scripted(demo.SCRIPT["tester"] if actor == "tester" else [FIXED, "TASK_DONE"])

    job = BugJob(repo=shop, bug=demo.BUG, racers=2, out=tmp_path / "runs")
    result = run(job, model_for, yes, quiet)
    assert result.winner.actor == "fixer-2" and len(result.repairs) == 1


def test_everyone_breaking_down_is_reported(image, shop, tmp_path):
    def model_for(actor):
        if actor == "tester":
            return Scripted(demo.SCRIPT["tester"])
        raise ModelError("เครดิตหมด")

    job = BugJob(repo=shop, bug=demo.BUG, racers=2, out=tmp_path / "runs")
    with pytest.raises(ModelError, match="เครดิตหมด"):
        run(job, model_for, yes, quiet)
    (trace,) = (tmp_path / "runs").glob("*/trace.jsonl")
    last = json.loads(trace.read_text(encoding="utf-8").splitlines()[-1])
    assert last["event"] == "error" and last["message"] == "เครดิตหมด"


def test_unsolved_work_is_kept_but_not_applied(image, shop, tmp_path):
    replies = {"tester": demo.SCRIPT["tester"], "fixer-1": ["```bash\necho x >> notes.txt\n```"]}
    job = BugJob(repo=shop, bug=demo.BUG, max_steps=3, out=tmp_path / "runs")
    replies["fixer-1"] *= 3
    result = run(job, lambda actor: Scripted(replies[actor]), yes, quiet)
    assert result.winner is None and b"notes.txt" in (result.folder / "patch.diff").read_bytes()
    with pytest.raises(JobError, match="ยังไม่ผ่าน"):
        apply(result.folder)


@pytest.mark.parametrize(
    ("options", "message"),
    [
        ({}, "บอกอาการ"),
        ({"test": "true"}, "ผ่านอยู่แล้ว"),
        ({"test": "no-such-command"}, "รันคำสั่งเทสต์ไม่ได้"),
    ],
)
def test_refuses_to_start_without_something_to_prove(image, shop, tmp_path, options, message):
    with pytest.raises(JobError, match=message):
        run(BugJob(repo=shop, out=tmp_path / "runs", **options), Scripted, yes, quiet)
    assert not (tmp_path / "runs").exists()


def test_problems_are_shown_as_messages(tmp_path, capsys, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_AUTH_TOKEN", raising=False)
    assert main(["fix", str(tmp_path / "missing"), "x"]) == 2
    assert main(["fix", str(tmp_path), "x"]) == 2
    assert main(["apply", "--out", str(tmp_path)]) == 2
    screen = capsys.readouterr().out
    assert "ไม่พบโฟลเดอร์" in screen and "ANTHROPIC_API_KEY" in screen and "ยังไม่มีผลงาน" in screen


@pytest.fixture
def typed(monkeypatch):
    """แกล้งพิมพ์ตอบตอนถูกถาม แล้วคืนสิ่งที่ approve ตอบกลับ"""
    import argparse
    import io

    from rich.console import Console

    from yok.agents import Proof
    from yok.cli import _approver
    from yok.view import View

    def answer(text):
        monkeypatch.setattr("sys.stdin", io.StringIO(text))
        view = View(Console(file=io.StringIO()))
        proof = Proof("pytest", "FAILED", "note", b"+++ b/t.py\n+x = 1\n", ("t.py",))
        return _approver(argparse.Namespace(yes=False), view)(proof)

    return answer


def test_approval_reads_plain_answers(typed):
    assert typed("\n") == typed("y\n") == typed("ใช่\n") == ""
    assert typed("ลองกับ 11 ชิ้นด้วย\n") == "ลองกับ 11 ชิ้นด้วย"
    with pytest.raises(JobError, match="เลิกแล้ว"):
        typed("q\n")
    with pytest.raises(JobError, match="--yes"):
        typed("")
