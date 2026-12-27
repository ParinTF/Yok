"""กติกาของงานแก้บั๊ก: คนเขียนเทสต์ คนแก้ และตัวจับผิด รันกับ Docker จริงแต่ใช้คำตอบที่เขียนเตรียมไว้"""

from dataclasses import replace

import pytest

from yok import demo
from yok.agents import field, fields, fix, prose
from yok.bugs import BugGoal, write_test
from yok.models import Scripted

SUITE = "python -m unittest -q"
TEN = "python -m unittest tests.test_ten_pieces -q"
RIGHT = "```bash\nsed -i 's/qty > BULK/qty >= BULK/' shop/pricing.py\n```"
SLOPPY = "```bash\nsed -i 's/qty > BULK_QTY/qty > 8/' shop/pricing.py\n```"


def bash(command):
    return f"```bash\n{command}\n```"


def new_test(name, price, qty):
    lines = [
        "import unittest",
        "from shop.pricing import subtotal",
        "class T(unittest.TestCase):",
        "    def test_it(self):",
        f"        self.assertEqual(subtotal(100, {qty}), {price})",
    ]
    return bash(f"cat > tests/{name}.py <<'EOF'\n" + "\n".join(lines) + "\nEOF")


def done(**fields):
    lines = [f"{name}: {value}" for name, value in fields.items()]
    return "\n".join([*lines, "TASK_DONE"])


def ask(bench, replies, suite="", approve=lambda proof: "", **changes):
    """ให้คนเขียนเทสต์ทำงานตามคำตอบที่เตรียมไว้"""
    table = replace(bench.bench, **changes)
    return write_test(table, bench.lab, demo.BUG, Scripted(replies), suite, approve)


@pytest.fixture
def ten(bench):
    """เทสต์ของ 10 ชิ้นที่ยืนยันแล้ว"""
    proof, _ = ask(bench, demo.SCRIPT["tester"])
    bench.events.clear()
    return proof


def told(bench, actor):
    """เหตุผลที่เราตีกลับ เรียงตามลำดับ"""
    return [e.output for e in bench.events if e.actor == actor and e.kind == "verify" and not e.ok]


@pytest.mark.parametrize(
    "line",
    ["TEST: pytest a*", "- TEST: `pytest a*`", "**TEST:** pytest a*", "  > TEST:   pytest a*  "],
)
def test_field_reads_the_ways_models_write_it(line):
    assert field("TEST", f"คำอธิบาย\n{line}\nTASK_DONE") == "pytest a*"


def test_prose_keeps_only_what_people_read():
    assert prose("แก้แล้ว\n\nTEST: x\nSUITE: y\nTASK_DONE") == "แก้แล้ว"
    assert field("TEST", "ไม่มี") == ""
    assert fields("TRY", "TRY: GET /a\n- TRY: `GET /b`\nx") == ["GET /a", "GET /b"]


def test_tester_is_sent_back_until_the_test_really_shows_the_bug(bench):
    replies = [
        done(SUITE="none"),
        done(TEST=TEN),
        new_test("test_three", 300, 3),
        done(TEST="python -m unittest tests.test_three -q"),
        bash("rm tests/test_three.py; echo '# x' >> shop/pricing.py"),
        new_test("test_ten_pieces", 900, 10),
        done(TEST=TEN),
        bash("git checkout yok-base -- shop"),
        done(TEST="no-such-runner"),
        "ใช้ 10 ชิ้น\n" + done(TEST=TEN, SUITE=SUITE),
    ]
    proof, suite = ask(bench, replies)
    reasons = told(bench, "tester")
    expected = ["Add a line `TEST", "no new test file", "test passes", "Undo your", "cannot run"]
    assert [part in reason for part, reason in zip(expected, reasons, strict=True)] == [True] * 5
    assert proof.files == ("tests/test_ten_pieces.py",) and suite == SUITE
    assert "1000 != 900" in proof.output and proof.note == "ใช้ 10 ชิ้น"


def test_person_can_ask_for_a_different_test(bench):
    wishes = iter(["ขอเป็น 11 ชิ้นด้วย", ""])
    replies = [new_test("test_ten_pieces", 900, 10), done(TEST=TEN), bash("true"), done(TEST=TEN)]
    assert ask(bench, replies, SUITE, lambda proof: next(wishes))
    assert "ขอเป็น 11 ชิ้นด้วย" in told(bench, "tester")[0]


def test_tester_that_never_succeeds_gives_nothing(bench):
    assert ask(bench, [bash("true")], max_steps=1) is None


def repair(bench, proof, commands, critic_rounds=0, max_steps=30, **scripts):
    """ให้คนแก้ตัวที่ 1 ทำงานกับบั๊กเดียวกันเสมอ ต่างกันแค่คำตอบที่เตรียมไว้"""
    actors = {name.replace("_", "-"): Scripted(replies) for name, replies in scripts.items()}
    goal = BugGoal(bench.lab, demo.BUG, ["tests"], commands, proof.output, proof)
    table = replace(bench.bench, max_steps=max_steps)
    return fix(table, goal, 1, actors.__getitem__, critic_rounds)


def test_fixer_cannot_pass_by_editing_the_test(bench, ten):
    cheat = bash("sed -i 's/900/1000/' tests/test_ten_pieces.py")
    work = repair(bench, ten, [TEN, SUITE], fixer_1=[cheat, done(), RIGHT, done()])
    assert "were dropped: tests/test_ten_pieces.py" in told(bench, "fixer-1")[0]
    assert work.solved and work.ignored == ("tests/test_ten_pieces.py",)
    assert b"tests/" not in work.patch and work.lines == 2


def test_critic_sends_a_sloppy_fix_back(bench, ten):
    nine = "python -m unittest tests.test_review_1_1 -q"
    work = repair(
        bench,
        ten,
        [TEN, SUITE],
        critic_rounds=2,
        fixer_1=[SLOPPY, done(), bash("sed -i 's/qty > 8/qty > 9/' shop/pricing.py"), done()],
        critic_1=[
            new_test("test_nine", 900, 9),
            done(WHY="x", TEST="python -m unittest tests.test_nine -q"),
            bash("mv tests/test_nine.py tests/test_review_1_1.py"),
            done(WHY="9 ชิ้นก็ได้ลด", TEST=nine),
            done(TEST="none"),
        ],
    )
    assert "`review_1_1` in its name" in told(bench, "critic-1")[0]
    assert "9 ชิ้นก็ได้ลด" in told(bench, "fixer-1")[0]
    assert work.solved and [case.note for case in work.found] == ["9 ชิ้นก็ได้ลด"]
    assert work.disputes == ()


def test_unfixed_complaint_is_checked_again(bench, ten):
    work = repair(
        bench,
        ten,
        [TEN],
        critic_rounds=1,
        fixer_1=[SLOPPY, done(), done(), bash("sed -i 's/> 8/> 9/' shop/pricing.py"), done()],
        critic_1=[
            new_test("test_review_1_1", 900, 9),
            done(WHY="9 ชิ้น", TEST="python -m unittest tests.test_review_1_1 -q"),
        ],
    )
    assert "reviewer's test still fails" in told(bench, "fixer-1")[1]
    assert work.solved and len(work.found) == 1


def test_wrong_complaint_is_left_for_a_person(bench, ten):
    # ตัวจับผิดเข้าใจผิดว่า 11 ชิ้นต้องจ่ายเต็ม คนแก้จึงไม่ควรถูกบังคับให้แก้ตาม
    work = repair(
        bench,
        ten,
        [TEN, SUITE],
        critic_rounds=1,
        fixer_1=[RIGHT, done(), done(DISPUTE="คำอธิบายบอกว่า 10 ชิ้นขึ้นไปลด")],
        critic_1=[
            new_test("test_review_1_1", 1100, 11),
            done(WHY="11 ชิ้นไม่ควรลด", TEST="python -m unittest tests.test_review_1_1 -q"),
        ],
    )
    assert work.solved and work.found == ()
    (dispute,) = work.disputes
    assert dispute.proof.note == "11 ชิ้นไม่ควรลด" and "10 ชิ้นขึ้นไปลด" in dispute.answer


def test_critic_that_breaks_its_own_rules_is_ignored(bench, ten):
    # ตัวจับผิดที่หาหลักฐานไม่ได้ภายในโควตา ถือว่าไม่มีเรื่องจะแจ้ง
    scripts = {"fixer_1": [RIGHT, done()], "critic_1": [bash("true")] * 12}
    work = repair(bench, ten, [TEN, SUITE], critic_rounds=1, **scripts)
    assert work.solved and work.found == () and work.disputes == ()


def test_running_out_of_steps_keeps_a_fix_that_already_works(bench, ten):
    work = repair(bench, ten, [TEN, SUITE], critic_rounds=1, max_steps=1, fixer_1=[RIGHT])
    assert work.solved and work.reason == "max_steps"
