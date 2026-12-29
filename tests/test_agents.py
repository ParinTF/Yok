"""กติกาของงานแก้บั๊ก: คนเขียนเทสต์ คนแก้ และตัวจับผิด รันกับ Docker จริงแต่ใช้คำตอบที่เขียนเตรียมไว้"""

from dataclasses import replace
from types import SimpleNamespace

import pytest

from yok import demo
from yok.agents import TOO_LATE, WHOLE_STORY, Bench, field, fields, fix, prose
from yok.bugs import BugGoal, old_tests, write_test
from yok.lab import Lab
from yok.loop import Meter
from yok.models import Scripted
from yok.sandbox import snapshot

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
    """ให้คนเขียนเทสต์ทำงานตามคำตอบที่เตรียมไว้ พอถูกถามต่อว่ายังขาดอะไร ก็ส่งคำตอบสุดท้ายอีกครั้ง"""
    table = replace(bench.bench, **changes)
    script = Scripted([*replies, replies[-1]])
    return write_test(table, bench.lab, demo.BUG, script, suite, approve)


@pytest.fixture
def ten(bench):
    """เทสต์ของ 10 ชิ้นที่ยืนยันแล้ว"""
    proof, _ = ask(bench, demo.SCRIPT["tester"])
    bench.events.clear()
    return proof


def told(bench, actor):
    """เหตุผลที่เราตีกลับ เรียงตามลำดับ ไม่นับที่ถามต่อตอนเทสต์ใช้ได้แล้ว"""
    back = [e.output for e in bench.events if e.actor == actor and e.kind == "verify" and not e.ok]
    return [output for output in back if not output.startswith("That test counts")]


@pytest.mark.parametrize(
    "line",
    [
        "TEST: pytest a*",
        "- TEST: `pytest a*`",
        "**TEST:** pytest a*",
        "  > TEST:   pytest a*  ",
        "TEST: pytest a* && TASK_DONE",
        "- `TEST: pytest a*`",
        "2. **`TEST`**: `pytest a*`",
        "`TEST: pytest a*` รันเฉพาะอันใหม่",
    ],
)
def test_field_reads_the_ways_models_write_it(line):
    assert field("TEST", f"คำอธิบาย\n{line}\nTASK_DONE") == "pytest a*"


def test_prose_keeps_only_what_people_read():
    assert prose("แก้แล้ว\n\nTEST: x\n- `SUITE: y`\nTASK_DONE") == "แก้แล้ว"
    assert field("TEST", "ไม่มี") == ""
    assert field("TEST", "ดูครบทุกกรณีแล้ว TEST: none\nTASK_DONE") == "none"
    assert fields("TRY", "TRY: GET /a\n- TRY: `GET /b`\nx") == ["GET /a", "GET /b"]
    assert fields("NAME", "- `NAME: a.py f(x)` คืน `int`", whole=True) == ["a.py f(x) คืน int"]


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
        done(TEST=f"{TEN} -k nothing"),
        done(TEST=f'{TEN} -k "ten'),
        done(TEST=TEN, SUITE=f"{SUITE} |"),
        bash("ls"),
        "ใช้ 10 ชิ้น\n" + done(TEST=TEN, SUITE=SUITE),
    ]
    proof, suite = ask(bench, replies)
    reasons = told(bench, "tester")
    expected = ["Add a line `TEST", "no new test file", "exit code 0", "Undo your", "cannot run"]
    expected += ["never gets to", "TEST command is not valid", "SUITE command is not valid"]
    assert [part in reason for part, reason in zip(expected, reasons, strict=True)] == [True] * 8
    assert proof.files == ("tests/test_ten_pieces.py",) and suite == SUITE
    assert "1000 != 900" in proof.output and proof.note == "ใช้ 10 ชิ้น"


def test_old_tests_are_only_corrected_where_they_forbid_what_was_asked(bench):
    old, back = "tests/test_pricing.py", bash("git checkout yok-base -- .")
    twenty = "python -m unittest tests.test_twenty -q"
    ready = done(TEST=twenty, SUITE=SUITE)
    replies = [
        new_test("test_twenty", 1600, 20),
        bash(f"sed -i '/1800/d' {old}"),  # เหลือฟังก์ชันเปล่า ไฟล์จึงพัง
        ready,
        back,
        bash(f"sed -i 's/self.*1800)/pass/' {old}"),  # เอาข้อที่ไม่อยากทำออก
        ready,
        bash(f"git checkout yok-base -- {old}; echo '# ขอเพิ่ม' >> {old}"),
        ready,
        bash(f"rm {old}"),
        ready,
        back,
        bash("sed -i 's/VAT_RATE = 0.07/VAT_RATE = 7/' shop/pricing.py"),  # เทสต์เดิมล้ม แต่ไม่ใช่เทสต์
        ready,
        back,
        bash(f"sed -i 's/20), 1800/20), 1600/' {old}"),
        done(TEST=twenty, SUITE="none"),
        ready,
    ]
    proof, _ = ask(bench, replies)
    reasons = told(bench, "tester")
    expected = [f"left a mistake in {old}", "still pass on the code"]
    expected += ["in a new file, and undo it there"]
    expected += [f"existing files: {old}", "existing files: shop/pricing.py"]
    expected += [f"existing files: {old}"]
    assert [part in reason for part, reason in zip(expected, reasons, strict=True)] == [True] * 6
    assert proof.files == ("tests/test_twenty.py",) and b"test_pricing" not in proof.patch
    assert b"+        self.assertEqual(subtotal(100, 20), 1600)" in proof.edits

    # คนแก้กับตัวจับผิดทำงานกับเทสต์ที่แก้แล้ว และตัวจับผิดต้องรู้ว่าอะไรถูกแก้
    rule = "sed -i 's/1 - BULK_DISCOUNT/1 - (0.2 if qty >= 20 else BULK_DISCOUNT)/' shop/pricing.py"
    scripts = {"fixer_1": [bash(rule), done()], "critic_1": [done(TEST="none")]}
    work = repair(bench, proof, [twenty, SUITE], critic_rounds=1, **scripts)
    assert work.solved and work.steps == 2
    (begun,) = [e for e in bench.events if e.actor == "critic-1" and e.kind == "begin"]
    assert "These tests were in the repository before" in begun.message
    assert "-        self.assertEqual(subtotal(100, 20), 1800)" in begun.message


def test_old_tests_are_known_by_their_place_or_their_content():
    files = {
        "tests/golden/bill.json": "{}",
        "Shop.Tests/Fakes.cs": "class Clock {}",
        "ShopTests/BillTests.cs": "  [Fact]\n  public void Adds() {}",
        "bill/limit_test.go": "func TestLimit(t *testing.T) {}",
        "src/bill.spec.ts": "describe('bill', () => {})",
        "Shop.Tests/Shop.Tests.csproj": "<Project Sdk='Microsoft.NET.Sdk' />",
        "src/ABTest.cs": "public class ABTest { }",
        "src/latest/bill.ts": "export const test = 1",
        "shop/pricing.py": "import unittest",
    }
    snapshot = SimpleNamespace(names=tuple(files), read=files.__getitem__)
    assert old_tests(SimpleNamespace(files=snapshot)) == list(files)[:5]


def test_person_can_ask_for_a_different_test(bench):
    wishes = iter(["ขอเป็น 11 ชิ้นด้วย", ""])
    replies = [new_test("test_ten_pieces", 900, 10), done(TEST=TEN), bash("ls"), done(TEST=TEN)]
    assert ask(bench, replies, SUITE, lambda proof: next(wishes))
    assert "ขอเป็น 11 ชิ้นด้วย" in told(bench, "tester")[0]


def test_a_test_that_breaks_before_it_checks_anything_is_no_proof(bench):
    wrong = "python -m unittest tests.test_wrong -q"
    replies = [
        bash("echo 'from shop.pricing import discount' > tests/test_wrong.py"),
        done(TEST=wrong, SUITE=SUITE),
        done(TEST=wrong, SUITE=SUITE),
    ]
    proof, _ = ask(bench, replies)
    assert "breaks before it checks anything" in told(bench, "tester")[0]
    # ถ้ายืนยันซ้ำว่า error นี้คือบั๊กจริงก็ยอม แล้วให้คนดูเอง
    assert "ImportError" in proof.output


def test_tester_that_never_succeeds_gives_nothing(bench):
    assert ask(bench, [bash("true")], max_steps=1) is None


def test_the_test_writer_is_asked_once_what_its_test_lets_through(bench):
    more = bash("echo '# ราคาสุทธิรวม VAT' >> tests/test_ten_pieces.py")
    first = [new_test("test_ten_pieces", 900, 10), done(TEST=TEN, SUITE=SUITE)]
    proof, _ = ask(bench, [*first, more, "ครบแล้ว\n" + done(TEST=TEN, SUITE=SUITE)])
    assert "# ราคาสุทธิรวม VAT" in proof.patch.decode() and proof.note == "ครบแล้ว"
    (asked,) = [e for e in bench.events if e.kind == "look_back"]
    (question,) = [e.output for e in bench.events if e.kind == "verify" and not e.ok]
    assert any("ซื้อตั้งแต่ 10 ชิ้นขึ้นไปลด 10%" in place for place in asked.places)
    assert all(place in question for place in asked.places) and "start with number" in question
    assert [e.kind for e in bench.events].count("proof") == 1  # คนได้ดูแค่อันสุดท้าย

    # หมดรอบก่อนจะตอบ เทสต์แรกก็ยังใช้ได้
    bench.events.clear()
    proof, _ = ask(bench, first, max_steps=2)
    assert "VAT" not in proof.patch.decode() and [e.kind for e in bench.events][-1] == "answer"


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


def test_fixer_cannot_change_old_tests_wherever_they_are(shop, image, tmp_path):
    (shop / "tests").rename(shop / "checks")
    old = "checks/test_pricing.py"
    (shop / old).write_text(
        (shop / old).read_text(encoding="utf-8").replace("20), 1800", "10), 900"), encoding="utf-8"
    )
    suite = "python -m unittest checks.test_pricing -q"
    replies = [bash(f"sed -i 's/900/1000/' {old}"), done(), RIGHT, done()]
    events = []
    with Lab(snapshot(shop), image) as lab:
        table = Bench(Meter(10**9), lambda actor, kind, data: events.append((kind, data)))
        goal = BugGoal(lab, demo.BUG, [], [suite], "ล้มอยู่")
        work = fix(table, goal, 1, {"fixer-1": Scripted(replies)}.__getitem__)
    refused = next(data["output"] for kind, data in events if kind == "verify" and not data["ok"])
    assert f"were dropped: {old}" in refused
    assert work.solved and work.ignored == (old,) and b"checks/" not in work.patch
    assert "every other test that is already there" in dict(events)["begin"]["system"]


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
            done(WHY="ยังผิด", TEST="python -m unittest tests.test_nine -q"),
            bash("echo 'import tests.test_nine' > tests/test_review_1_1.py"),
            *[done(WHY="ยังผิด", TEST=nine)] * 2,  # ยืนยันซ้ำก็ไม่ผ่าน
            # ไฟล์ที่มันลองเล่นไว้ก่อนหน้านี้ยังอยู่ แต่ไม่ต้องติดไปด้วย
            bash("cp tests/test_nine.py tests/test_review_1_1.py"),
            done(WHY="9 ชิ้นก็ได้ลด", TEST=nine),
            done(TEST="none"),
        ],
    )
    unnamed, *broken = told(bench, "critic-1")
    assert "`review_1_1` in its name" in unnamed
    assert len(broken) == 2 and all("breaks before it checks" in reason for reason in broken)
    assert "9 ชิ้นก็ได้ลด" in told(bench, "fixer-1")[0]
    (case,) = work.found
    assert work.solved and case.note == "9 ชิ้นก็ได้ลด"
    assert case.files == ("tests/test_review_1_1.py",) and b"test_nine" not in case.patch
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


def test_the_reviewers_test_can_be_run_but_is_not_part_of_the_fix(bench, ten):
    # ตัวจับผิดวางไฟล์ไว้นอกโฟลเดอร์ tests ซึ่งเป็นที่ที่คนแก้แตะได้
    check = "python -m unittest review_1_1 -q"
    file = new_test("x", 900, 9).replace("tests/x.py", "review_1_1.py")
    work = repair(
        bench,
        ten,
        [TEN, SUITE],
        critic_rounds=1,
        fixer_1=[
            SLOPPY,
            done(),
            bash(f"{check}; echo '# ขอแก้เทสต์ด้วย' >> review_1_1.py"),
            bash("sed -i 's/> 8/> 9/' shop/pricing.py"),
            done(),
        ],
        critic_1=[file, done(WHY="9 ชิ้นก็ได้ลด", TEST=check)],
    )
    tried = [e for e in bench.events if e.actor == "fixer-1" and e.kind == "command"][1]
    assert "1 failure" in tried.output or "FAILED (failures=1)" in tried.output
    assert told(bench, "fixer-1")[0].endswith(WHOLE_STORY)
    assert work.solved and len(work.found) == 1 and work.ignored == ()
    assert b"review_1_1" not in work.patch and work.lines == 2


def test_a_review_that_never_ended_is_not_called_clean(bench, ten):
    # โมเดลตัวเล็กเคยเขียนเทสต์ไว้ในข้อความปิดงานซ้ำๆ จนหมดรอบ โดยไม่ได้สร้างไฟล์จริงสักครั้ง
    talk = done(WHY="อาจจะผิด", TEST="cat > review_1_1.py")
    work = repair(bench, ten, [TEN], critic_rounds=1, fixer_1=[SLOPPY, done()], critic_1=[talk] * 9)
    assert work.solved and not work.reviewed
    [cleared] = [event for event in bench.events if event.kind == "cleared"]
    assert not cleared.finished
    asked = [
        event for event in bench.events if event.actor == "critic-1" and event.kind == "verify"
    ]
    assert len(asked) == 6 and "Write the test and run it first" in asked[0].output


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


def test_people_do_not_get_words_they_cannot_read(bench, ten):
    mixed = "แก้แล้ว ของที่ส่ง进来ไม่ถูกแก้\nTASK_DONE"
    work = repair(bench, ten, [TEN, SUITE], fixer_1=[RIGHT, mixed, mixed.replace("进来", "เข้ามา")])
    assert "cannot read 进来" in told(bench, "fixer-1")[0]
    assert work.solved and work.summary == "แก้แล้ว ของที่ส่งเข้ามาไม่ถูกแก้"
    english = [RIGHT, "Fixed the limit.\nTASK_DONE", "แก้เงื่อนไขแล้ว\nTASK_DONE"]
    assert repair(bench, ten, [TEN, SUITE], fixer_1=english).summary == "แก้เงื่อนไขแล้ว"
    # ขอครั้งเดียวพอ ถ้ายังเหมือนเดิมก็ดีกว่าไม่ได้งาน
    work = repair(bench, ten, [TEN, SUITE], fixer_1=[RIGHT, mixed, mixed])
    assert work.solved and "进来" in work.summary


def test_rewriting_only_what_people_read_is_enough(bench):
    mixed = "เทสต์ใหม่目前ยังล้มอยู่\n" + done(TEST=TEN, SUITE=SUITE)
    again = "เทสต์ใหม่ตอนนี้ยังล้มอยู่\n```bash\necho ok\n```"  # ไม่ได้ส่งคำสั่งรันเทสต์มาซ้ำ
    proof, suite = ask(bench, [new_test("test_ten_pieces", 900, 10), mixed, again])
    assert (proof.command, suite, proof.note) == (TEN, SUITE, "เทสต์ใหม่ตอนนี้ยังล้มอยู่")


def test_a_fix_finished_on_the_last_step_is_reviewed_too(bench, ten):
    scripts = {"fixer_1": [RIGHT], "critic_1": [done(TEST="none")]}
    work = repair(bench, ten, [TEN, SUITE], critic_rounds=1, max_steps=1, **scripts)
    assert work.solved and work.reason == "max_steps" and work.disputes == ()

    review = [
        new_test("test_review_1_1", 900, 9),
        done(WHY="9 ชิ้นก็ได้ลด", TEST="python -m unittest tests.test_review_1_1 -q"),
    ]
    scripts = {"fixer_1": [SLOPPY], "critic_1": review}
    work = repair(bench, ten, [TEN, SUITE], critic_rounds=1, max_steps=1, **scripts)
    (dispute,) = work.disputes  # แก้ต่อไม่ทันแล้ว แต่คนอ่านต้องได้รู้
    assert work.solved and dispute.proof.note == "9 ชิ้นก็ได้ลด" and dispute.answer == TOO_LATE


BANNER = """from .pricing import BULK_QTY


def banner(qty):
    return "ลดแล้ว" if qty > BULK_QTY else ""
"""


@pytest.mark.parametrize("also", [True, False])
def test_the_fixer_is_asked_once_about_places_written_the_same_way(shop, image, ten, also):
    for name in ("banner.py", "old_banner.py"):
        (shop / "shop" / name).write_text(BANNER, encoding="utf-8")
    events = []

    def record(actor, kind, data):
        events.append((kind, data))

    remove = bash("rm shop/old_banner.py")
    there = bash("sed -i 's/qty > BULK/qty >= BULK/' shop/banner.py")
    done = ["แก้แล้ว\nTASK_DONE", "แก้ครบแล้ว\nTASK_DONE"]
    replies = [remove, RIGHT, done[0], *([there] if also else []), done[1]]
    with Lab(snapshot(shop), image) as lab:
        goal = BugGoal(lab, demo.BUG, ("tests",), [ten.command, SUITE], ten.output, ten)
        repair = fix(Bench(Meter(10**9), record), goal, 1, lambda actor: Scripted(replies))
    (asked,) = [data["places"] for kind, data in events if kind == "look_back"]
    assert asked == ['shop/banner.py:5 return "ลดแล้ว" if qty > BULK_QTY else ""']
    (told,) = [data["output"] for kind, data in events if kind == "verify" and not data["ok"]]
    assert asked[0] in told and told.endswith(WHOLE_STORY)
    assert repair.solved and repair.summary == "แก้ครบแล้ว"
    assert (b"shop/banner.py" in repair.patch) == also
