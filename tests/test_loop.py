"""เทสต์ของ loop ล้วนๆ ใช้ของปลอมทั้งหมด ไม่ต้องมี Docker หรือ API key"""

from yok.loop import Check, CommandResult, Meter, Reply, Usage, solve

FREE = Usage()


class Recorded:
    """โมเดลปลอมที่ตอบตามบทและจำว่าเราส่งอะไรให้บ้าง"""

    name = "fake"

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


def test_command_wins_when_done_comes_in_the_same_reply():
    _, ran, *_ = play(Recorded(bash("ls") + "\n\nTASK_DONE", "TASK_DONE"))
    assert ran == ["ls"]


def test_checks_once_more_when_steps_run_out():
    outcome, _, claims, _ = play(Recorded(bash("a"), bash("b")), checks=[True], max_steps=2)
    assert (outcome.solved, outcome.reason, outcome.steps) == (True, "max_steps", 2)
    assert claims == [""]  # ข้อความว่างคือเราตรวจเอง ไม่ใช่โมเดลบอกว่าเสร็จ
    outcome, *_ = play(Recorded(bash("a")), checks=[False], max_steps=1)
    assert not outcome.solved


def test_stops_at_the_token_budget():
    model = Recorded(*[bash("a")] * 9, usage=Usage(input=40, cache_read=50, output=10))
    outcome, ran, _, meter = play(model, checks=[False], budget=250)
    assert outcome.reason == "token_budget"
    assert len(ran) == 3
    assert meter.used == Usage(input=120, cache_read=150, output=30)


def test_verify_can_read_what_the_model_said():
    _, _, claims, _ = play(Recorded("TEST: pytest\nTASK_DONE"))
    assert claims == ["TEST: pytest\nTASK_DONE"]


def test_empty_reply_is_not_sent_back_empty():
    # API ปฏิเสธข้อความว่าง ถ้าส่งกลับไปตรงๆ งานจะล่มทั้งงาน
    model = Recorded("", "TASK_DONE")
    play(model)
    assert model.seen[1][1] == {"role": "assistant", "content": "(empty reply)"}


def test_roles_alternate():
    model = Recorded("หือ", bash("a"), "TASK_DONE", "TASK_DONE")
    play(model, checks=[False, True])
    roles = [message["role"] for message in model.seen[-1]]
    assert roles == ["user", "assistant"] * 3 + ["user"]
