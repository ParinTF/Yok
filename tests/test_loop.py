"""เทสต์ของ loop ล้วนๆ ใช้ของปลอมทั้งหมด ไม่ต้องมี Docker หรือ API key"""

import pytest

from yok.loop import PLAIN, Check, CommandResult, Meter, Reply, Share, TooLong, Usage, solve

FREE = Usage()


class Recorded:
    """โมเดลปลอมที่ตอบตามบทและจำว่าเราส่งอะไรให้บ้าง"""

    name = "fake"
    manner = PLAIN

    def __init__(self, *replies, usage=FREE):
        self.replies = list(replies)
        self.usage = usage
        self.seen = []

    def ask(self, system, messages):
        self.seen.append([dict(message) for message in messages])
        return Reply(self.replies.pop(0), self.usage)


def bash(command):
    return f"ลองดู\n\n```bash\n{command}\n```"


def play(model, checks=(True,), budget=10**9, **options):
    ran, claims, pending = [], [], list(checks)

    def run(command):
        ran.append(command.strip())
        return CommandResult(3, "boom")

    def verify(text):
        claims.append(text)
        ok = pending.pop(0)
        return Check(ok, "ok" if ok else "FAILED (failures=1)")

    meter = Meter(budget)
    outcome = solve("งาน", model, run, verify, system="sys", meter=meter, **options)
    return outcome, ran, claims, meter


def test_runs_the_command_and_sends_the_result_back():
    model = Recorded(bash("ls"), "TASK_DONE")
    outcome, ran, *_ = play(model)
    assert ran == ["ls"]
    assert model.seen[1][-1] == {"role": "user", "content": "exit code: 3\nboom"}
    assert (outcome.solved, outcome.reason, outcome.steps) == (True, "done", 2)


def test_does_not_believe_done_until_the_check_passes():
    model = Recorded("TASK_DONE", bash("fix"), "เสร็จแล้ว\n\nTASK_DONE")
    outcome, ran, *_ = play(model, checks=[False, True])
    assert "FAILED (failures=1)" in model.seen[1][-1]["content"]
    assert ran == ["fix"]
    assert outcome.solved


def test_runs_nothing_when_the_reply_has_no_block_or_two():
    model = Recorded("คิดดูก่อน", bash("a") + "\n" + bash("b"), "TASK_DONE")
    outcome, ran, *_ = play(model)
    assert ran == []
    assert "had 0 bash blocks" in model.seen[1][-1]["content"]
    assert "had 2 bash blocks" in model.seen[2][-1]["content"]
    assert outcome.solved


def test_longer_fence_can_hold_backticks():
    script = "cat > README.md <<'EOF'\n```\nhi\n```\nEOF"
    _, ran, *_ = play(Recorded(f"````bash\n{script}\n````", "TASK_DONE"))
    assert ran == [script]


def test_a_command_in_the_last_reply_is_run_before_the_check():
    # บางตัวสั่งดูอะไรอีกนิดทุกครั้งที่บอกว่าเสร็จ ถ้ารอให้มันส่งมาแต่ข้อความอาจไม่จบสักที
    last = bash("ls") + "\n\nTASK_DONE"
    model = Recorded(last, last)
    outcome, ran, claims, _ = play(model, checks=[False, True])
    assert ran == ["ls", "ls"] and claims[0].split() == ["ลองดู", "TASK_DONE"]
    assert (outcome.solved, outcome.steps) == (True, 2)
    told = model.seen[1][-1]["content"]
    assert "boom" in told and "FAILED (failures=1)" in told


@pytest.mark.parametrize("command", ["true", ":", "echo ok", "cd /work && echo 'all done'"])
def test_a_command_that_does_nothing_means_done(command):
    model = Recorded(bash(command), bash(command), "TASK_DONE")
    outcome, ran, claims, _ = play(model, checks=[False, True])
    assert claims == ["ลองดู", "ลองดู"]  # ข้อความที่มาด้วยกันคือข้อความปิดงาน
    assert (outcome.solved, outcome.steps, outcome.closing) == (True, 2, "ลองดู")
    told = model.seen[1][-1]["content"]
    assert "FAILED (failures=1)" in told and "The last reply has to be one with no bash" in told


def test_the_last_lines_can_come_from_echo():
    script = "echo 'TEST: pytest -q new.py'; echo TASK_DONE"
    model, claims = Recorded(bash(script)), []

    def verify(text):
        claims.append(text)
        return Check(True, "")

    said = CommandResult(0, "TEST: pytest -q new.py\nTASK_DONE")
    solve("งาน", model, lambda _: said, verify, system="sys", meter=Meter(10**9))
    assert claims == ["ลองดู\n\nTEST: pytest -q new.py\nTASK_DONE"]


@pytest.mark.parametrize("command", ["echo hi > a.txt", "echo $(ls)", "true && ls", "ls"])
def test_other_commands_are_not_a_way_to_say_done(command):
    outcome, ran, claims, _ = play(Recorded(bash(command), "TASK_DONE"))
    assert ran == [command] and claims == ["TASK_DONE"]


def test_stops_a_model_that_keeps_doing_nothing():
    model = Recorded(*["```bash\ntrue\n```"] * 9)
    outcome, _, claims, _ = play(model, checks=[False])
    assert (outcome.reason, outcome.steps, claims) == ("stuck", 5, [""])
    assert "That command does nothing" in model.seen[1][-1]["content"]


def test_checks_once_more_when_steps_run_out():
    outcome, _, claims, _ = play(Recorded(bash("a"), bash("b")), checks=[True], max_steps=2)
    assert (outcome.solved, outcome.reason, outcome.steps) == (True, "max_steps", 2)
    assert claims == [""]  # ข้อความว่างคือเราตรวจเอง ไม่ใช่โมเดลบอกว่าเสร็จ
    outcome, *_ = play(Recorded(bash("a")), checks=[False], max_steps=1)
    assert not outcome.solved


def test_says_when_the_steps_are_almost_gone():
    model = Recorded(*[bash("a")] * 5)
    play(model, checks=[False], max_steps=5)
    told = [message["content"] for message in model.seen[-1] if message["role"] == "user"]
    assert ["Replies left" in text for text in told] == [False, False, True, True, True]
    assert "Replies left: 1." in told[-1]


def test_stops_a_model_that_only_talks():
    # ตอบเหมือนเดิมซ้ำๆ โดยไม่รันอะไร ปล่อยไว้ก็ไม่จบ
    replies = [bash("a"), *["TASK_DONE"] * 3, bash("b"), *["TASK_DONE"] * 9]
    outcome, ran, claims, _ = play(Recorded(*replies), checks=[False] * 9)
    assert (outcome.solved, outcome.reason, outcome.steps) == (False, "stuck", 10)
    assert len(ran) == 2 and len(claims) == 9


def test_stops_at_the_token_budget():
    model = Recorded(*[bash("a")] * 9, usage=Usage(input=40, cache_read=50, output=10))
    outcome, ran, _, meter = play(model, checks=[False], budget=250)
    assert outcome.reason == "token_budget"
    assert len(ran) == 3
    assert meter.used == Usage(input=120, cache_read=150, output=30)


def test_someone_with_a_small_share_is_told_to_wrap_up():
    model = Recorded(*[bash("a")] * 9, usage=Usage(input=99, output=10))
    whole = Meter(10_000)
    outcome = solve(
        "งาน",
        model,
        lambda script: CommandResult(0, ""),
        lambda text: Check(False, ""),
        system="sys",
        meter=Share(whole, written=30),
    )
    assert (outcome.reason, outcome.steps) == ("token_budget", 3)
    told = [message["content"] for message in model.seen[-1] if message["role"] == "user"]
    assert ["Time is nearly up" in text for text in told] == [False, False, True]
    assert whole.used.output == 30 and not whole.empty  # ที่เหลือของงานยังทำต่อได้


def test_a_share_can_begin_in_the_middle():
    share = Share(Meter(10_000))
    share.add(Usage(output=5_000))
    assert not share.low and not share.empty  # ยังไม่ได้จำกัดอะไร
    share.allow(100)
    share.add(Usage(output=59))
    assert not share.low
    share.add(Usage(output=1))
    assert share.low and not share.empty
    share.add(Usage(output=40))
    assert share.empty


def test_verify_can_read_what_the_model_said():
    _, _, claims, _ = play(Recorded("TEST: pytest\nTASK_DONE"))
    assert claims == ["TEST: pytest\nTASK_DONE"]


@pytest.mark.parametrize(
    "ending",
    [
        "แก้แล้ว TASK_DONE",
        "**TASK_DONE**",
        "  `TASK_DONE`.",
        "TASK_DONE  ",
        "WHY: x\n- TEST: `pytest`",
    ],
)
def test_sloppy_endings_still_count(ending):
    outcome, *_ = play(Recorded(ending))
    assert outcome.solved and outcome.steps == 1


def test_talking_about_the_ending_does_not_count():
    outcome, *_ = play(Recorded("TASK_DONE จะเขียนตอนเสร็จ", "TASK_DONE"))
    assert outcome.steps == 2


def test_empty_reply_is_not_sent_back_empty():
    # API ปฏิเสธข้อความว่าง ถ้าส่งกลับไปตรงๆ งานจะล่มทั้งงาน
    model = Recorded("", "TASK_DONE")
    play(model)
    assert model.seen[1][1]["content"] == "(empty reply)"


def test_roles_alternate():
    model = Recorded("หือ", bash("a"), "TASK_DONE", "TASK_DONE")
    play(model, checks=[False, True])
    roles = [message["role"] for message in model.seen[-1]]
    assert roles == ["user", "assistant"] * 3 + ["user"]


class Small(Recorded):
    """โมเดลที่รับข้อความรวมกันได้จำกัด"""

    room = 5000

    def ask(self, system, messages):
        if sum(len(message["content"]) for message in messages) > self.room:
            raise TooLong("ยาวไป")
        return super().ask(system, messages)


def test_old_results_make_room_for_new_ones():
    events = []
    model = Small(*[bash(f"cat {number} # {'x' * 900}") for number in range(9)], "TASK_DONE")
    outcome, ran, *_ = play(model, on_event=lambda kind, data: events.append(kind))
    assert outcome.solved and len(ran) == 9 and "shortened" in events
    last = model.seen[-1]
    assert last[0]["content"] == "งาน"  # โจทย์ต้องอยู่ครบเสมอ
    assert "cut to save space" in last[1]["content"] and "cat 0" in last[1]["content"]
    assert last[-1]["content"] == "exit code: 3\nboom"


def test_a_task_that_never_fits_is_not_retried_forever():
    model = Small("TASK_DONE")
    model.room = 1
    with pytest.raises(TooLong):
        play(model)
