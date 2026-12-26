"""กติกาของคนเขียนเทสต์ คนแก้ และตัวจับผิด รันกับ Docker จริงแต่ใช้คำตอบที่เขียนเตรียมไว้"""

import pytest

from yok import demo
from yok.agents import field, fix, prose, write_test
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


@pytest.fixture
def ten(bench):
    """เทสต์ของ 10 ชิ้นที่ยืนยันแล้ว"""
    proof, _ = write_test(bench.bench, Scripted(demo.SCRIPT["tester"]), "", lambda _: "")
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


def test_tester_is_sent_back_until_the_test_really_shows_the_bug(bench):
    model = Scripted(
        [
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
    )
    proof, suite = write_test(bench.bench, model, "", lambda _: "")
    reasons = told(bench, "tester")
    expected = ["Add a line `TEST", "no new test file", "test passes", "Undo your", "cannot run"]
    assert [part in reason for part, reason in zip(expected, reasons, strict=True)] == [True] * 5
    assert proof.files == ("tests/test_ten_pieces.py",) and suite == SUITE
    assert "1000 != 900" in proof.output and proof.note == "ใช้ 10 ชิ้น"


def test_person_can_ask_for_a_different_test(bench):
    wishes = iter(["ขอเป็น 11 ชิ้นด้วย", ""])
    model = Scripted(
        [new_test("test_ten_pieces", 900, 10), done(TEST=TEN), bash("true"), done(TEST=TEN)]
    )
    assert write_test(bench.bench, model, SUITE, lambda _: next(wishes))
    assert "ขอเป็น 11 ชิ้นด้วย" in told(bench, "tester")[0]


def test_tester_that_never_succeeds_gives_nothing(bench):
    patient = bench.bench.__class__(**{**bench.bench.__dict__, "max_steps": 1})
    assert write_test(patient, Scripted([bash("true")]), "", lambda _: "") is None


def cast(**scripts):
    actors = {name.replace("_", "-"): Scripted(replies) for name, replies in scripts.items()}
    return actors.__getitem__


def test_fixer_cannot_pass_by_editing_the_test(bench, ten):
    cheat = bash("sed -i 's/900/1000/' tests/test_ten_pieces.py")
    model_for = cast(fixer_1=[cheat, done(), RIGHT, done()])
    repair = fix(bench.bench, 1, model_for, [TEN, SUITE], ten.output, ten)
    assert "were dropped: tests/test_ten_pieces.py" in told(bench, "fixer-1")[0]
    assert repair.solved and repair.ignored == ("tests/test_ten_pieces.py",)
    assert b"tests/" not in repair.patch and repair.lines == 2


def test_critic_sends_a_sloppy_fix_back(bench, ten):
    nine = "python -m unittest tests.test_review_1_1 -q"
    model_for = cast(
        fixer_1=[SLOPPY, done(), bash("sed -i 's/qty > 8/qty > 9/' shop/pricing.py"), done()],
        critic_1=[
            new_test("test_nine", 900, 9),
            done(WHY="x", TEST="python -m unittest tests.test_nine -q"),
            bash("mv tests/test_nine.py tests/test_review_1_1.py"),
            done(WHY="9 ชิ้นก็ได้ลด", TEST=nine),
            done(TEST="none"),
        ],
    )
    repair = fix(bench.bench, 1, model_for, [TEN, SUITE], ten.output, ten, critic_rounds=2)
    assert "`review_1_1` in its name" in told(bench, "critic-1")[0]
    assert "9 ชิ้นก็ได้ลด" in told(bench, "fixer-1")[0]
    assert repair.solved and [case.note for case in repair.found] == ["9 ชิ้นก็ได้ลด"]
    assert repair.disputes == ()


def test_unfixed_complaint_is_checked_again(bench, ten):
    model_for = cast(
        fixer_1=[SLOPPY, done(), done(), bash("sed -i 's/> 8/> 9/' shop/pricing.py"), done()],
        critic_1=[
            new_test("test_review_1_1", 900, 9),
            done(WHY="9 ชิ้น", TEST="python -m unittest tests.test_review_1_1 -q"),
        ],
    )
    repair = fix(bench.bench, 1, model_for, [TEN], ten.output, ten, critic_rounds=1)
    assert "reviewer's test still fails" in told(bench, "fixer-1")[1]
    assert repair.solved and len(repair.found) == 1


def test_wrong_complaint_is_left_for_a_person(bench, ten):
    # ตัวจับผิดเข้าใจผิดว่า 11 ชิ้นต้องจ่ายเต็ม คนแก้จึงไม่ควรถูกบังคับให้แก้ตาม
    model_for = cast(
        fixer_1=[RIGHT, done(), done(DISPUTE="คำอธิบายบอกว่า 10 ชิ้นขึ้นไปลด")],
        critic_1=[
            new_test("test_review_1_1", 1100, 11),
            done(WHY="11 ชิ้นไม่ควรลด", TEST="python -m unittest tests.test_review_1_1 -q"),
        ],
    )
    repair = fix(bench.bench, 1, model_for, [TEN, SUITE], ten.output, ten, critic_rounds=1)
    assert repair.solved and repair.found == ()
    (dispute,) = repair.disputes
    assert dispute.proof.note == "11 ชิ้นไม่ควรลด" and "10 ชิ้นขึ้นไปลด" in dispute.answer


def test_critic_that_breaks_its_own_rules_is_ignored(bench, ten):
    # ตัวจับผิดที่หาหลักฐานไม่ได้ภายในโควตา ถือว่าไม่มีเรื่องจะแจ้ง
    model_for = cast(fixer_1=[RIGHT, done()], critic_1=[bash("true")] * 12)
    repair = fix(bench.bench, 1, model_for, [TEN, SUITE], ten.output, ten, critic_rounds=1)
    assert repair.solved and repair.found == () and repair.disputes == ()


def test_running_out_of_steps_keeps_a_fix_that_already_works(bench, ten):
    short = bench.bench.__class__(**{**bench.bench.__dict__, "max_steps": 1})
    repair = fix(short, 1, cast(fixer_1=[RIGHT]), [TEN, SUITE], ten.output, ten, critic_rounds=1)
    assert repair.solved and repair.reason == "max_steps"
