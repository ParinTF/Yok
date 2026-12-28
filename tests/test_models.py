"""ยิงตัวต่อโมเดลใส่เซิร์ฟเวอร์จำลองในเครื่อง เพื่อเช็กว่าส่งและอ่านข้อมูลถูกรูป"""

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from types import SimpleNamespace

import pytest

from yok.loop import BLOCK, PLAIN, CommandResult, Meter, TooLong, Usage, solve
from yok.models import (
    BASH,
    TOOL,
    Claude,
    ModelError,
    OpenAICompatible,
    load,
    plain,
    unlooped,
    unsaid,
)


@pytest.fixture
def server():
    """เซิร์ฟเวอร์ที่ตอบตาม state.answer และจำคำขอล่าสุดไว้"""

    class State:
        status, answer, path, body, tools = 200, {}, None, None, True

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            State.path = self.path
            State.body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            if State.body.get("max_tokens") == 1:  # แค่ลองว่ารับเครื่องมือไหม
                return self.send(200 if State.tools else 400, {"error": {"message": "no tools"}})
            given = State.answer(State.body) if callable(State.answer) else State.answer
            if State.body.get("stream") and State.status == 200:
                return self.stream(given)
            return self.send(State.status, given)

        def send(self, status, given):
            payload = json.dumps(given).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def stream(self, chunks):
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            if None in chunks:  # บอกว่าจะส่งมากกว่าที่ส่งจริง คนฟังจะเห็นเป็นสายหลุด
                self.send_header("Content-Length", "1000000")
            self.end_headers()
            for chunk in chunks:
                if chunk is None:
                    return
                try:
                    self.wfile.write(f"data: {json.dumps(chunk)}\n\n".encode())
                except OSError:  # คนฟังวางสายไปแล้ว
                    return
            self.wfile.write(b"data: [DONE]\n\n")

        def log_message(self, *_):
            pass

    httpd = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    State.url = f"http://127.0.0.1:{httpd.server_port}"
    yield State
    httpd.shutdown()


@pytest.fixture
def claude(server, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_BASE_URL", server.url)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    server.answer = {
        "id": "msg_1",
        "type": "message",
        "role": "assistant",
        "model": "claude-sonnet-5-6",
        "content": [
            {"type": "thinking", "thinking": "```bash\nrm -rf /\n```", "signature": "x"},
            {"type": "text", "text": "TASK_DONE"},
        ],
        "stop_reason": "end_turn",
        "stop_sequence": None,
        "usage": {
            "input_tokens": 5,
            "cache_creation_input_tokens": 20,
            "cache_read_input_tokens": 300,
            "output_tokens": 7,
        },
    }
    return Claude("claude-sonnet-5-6")


MESSAGES = [{"role": "user", "content": "hi"}]


def test_claude_sends_cached_request_and_reads_only_text(server, claude):
    reply = claude.ask("sys", MESSAGES)
    assert server.path == "/v1/messages"
    assert server.body == {
        "model": "claude-sonnet-5-6",
        "max_tokens": 16000,
        "system": "sys",
        "messages": MESSAGES,
        "cache_control": {"type": "ephemeral"},
    }
    assert reply.text == "TASK_DONE"
    assert reply.usage == Usage(input=5, cache_write=20, cache_read=300, output=7)


def test_claude_refusal_stops_the_job(server, claude):
    server.answer = {**server.answer, "stop_reason": "refusal", "content": []}
    with pytest.raises(ModelError, match="ปฏิเสธ"):
        claude.ask("sys", MESSAGES)


def test_claude_reports_api_errors(server, claude):
    server.status = 400
    server.answer = {
        "type": "error",
        "error": {"type": "invalid_request_error", "message": "credit balance is too low"},
    }
    with pytest.raises(ModelError, match="400.*credit balance"):
        claude.ask("sys", MESSAGES)


@pytest.mark.parametrize(
    ("message", "too_long"),
    [
        ("request (45012 tokens) exceeds the available context size (40960 tokens)", True),
        ("This model's maximum context length is 32768 tokens.", True),
        ("prompt is too long: 205000 tokens > 200000 maximum", True),
        ("model not found", False),
    ],
)
def test_a_conversation_that_does_not_fit_is_told_apart(server, message, too_long):
    server.status = 400
    server.answer = {"error": {"message": message, "type": "invalid_request_error"}}
    with pytest.raises(ModelError) as caught:
        load("qwen3.6", f"{server.url}/v1").ask("sys", MESSAGES)
    assert isinstance(caught.value, TooLong) is too_long


def test_claude_without_key_explains_what_to_do(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_AUTH_TOKEN", raising=False)
    with pytest.raises(ModelError, match="ANTHROPIC_API_KEY"):
        load("claude-sonnet-5-6", None)


def answer(text, usage=None, **more):
    """คำตอบที่มาทีละสามตัวอักษร เหมือนเซิร์ฟเวอร์จริง"""

    def chunk(**delta):
        return {
            "id": "1",
            "object": "chat.completion.chunk",
            "created": 1,
            "model": "qwen3-14b",
            "choices": [{"index": 0, "delta": delta, "finish_reason": None}],
        }

    chunks = [chunk(role="assistant", content=None)]
    for name, whole in {"content": text, **more}.items():
        if name == "tool_calls":
            chunks += [chunk(tool_calls=[part]) for part in whole]
        else:
            chunks += [chunk(**{name: whole[at : at + 3]}) for at in range(0, len(whole), 3)]
    return [*chunks, {**chunk(), "choices": [], "usage": usage}]


def test_openai_compatible_drops_thinking(server):
    server.answer = answer(
        "<think>\n```bash\nrm -rf /\n```\n</think>\nTASK_DONE",
        {
            "prompt_tokens": 100,
            "completion_tokens": 9,
            "total_tokens": 109,
            "prompt_tokens_details": {"cached_tokens": 60},
        },
    )
    model = load("qwen3-14b", f"{server.url}/v1")
    assert isinstance(model, OpenAICompatible)
    reply = model.ask("sys", MESSAGES)
    assert server.path == "/v1/chat/completions"
    assert server.body == {
        "model": "qwen3-14b",
        "messages": [{"role": "system", "content": "sys"}, *MESSAGES],
        "stream": True,
        "stream_options": {"include_usage": True},
        "tools": [BASH],
    }
    assert reply.text.strip() == "TASK_DONE"
    assert reply.usage == Usage(input=40, cache_read=60, output=9)


def test_openai_compatible_drops_thinking_that_was_cut_off(server):
    server.answer = answer("<think>\n```bash\nrm -rf /\n```\nยังคิดไม่จบ")
    reply = load("qwen3-14b", f"{server.url}/v1").ask("sys", MESSAGES)
    assert reply.text == ""
    assert reply.usage.output > 0  # เซิร์ฟเวอร์ไม่บอก ก็นับจากจำนวนชิ้นที่ได้


@pytest.mark.parametrize("name", ["content", "reasoning_content"])
def test_a_model_that_repeats_itself_is_stopped(server, name):
    server.answer = answer("", **{name: "คิดก่อน\n" + "0" * 60_000})
    reply = load("qwen3.6", f"{server.url}/v1").ask("sys", MESSAGES)
    assert reply.text == ("คิดก่อน\n0" if name == "content" else "")
    assert reply.usage.output < 1000


@pytest.mark.parametrize(
    ("text", "left"),
    [
        ("ลองดู\n```bash\nls\n```\n\n```bash\ncat a.py\n```\n\n", 1),
        ("0123456789" * 3 + "\n", 1),
        ("=", 1),
    ],
)
def test_only_the_repeating_end_is_cut(text, left):
    assert unlooped("ก่อนหน้า " + text * 1300) == "ก่อนหน้า " + text * left
    assert unlooped(text * 7) == text * 7


def test_a_reply_that_breaks_off_is_asked_for_again(server):
    whole = answer("TASK_DONE")
    asked = []

    def play(body):
        asked.append(body)
        return whole if len(asked) == 3 else [*whole[:2], None]

    server.answer = play
    assert load("qwen3.6", f"{server.url}/v1").ask("sys", MESSAGES).text == "TASK_DONE"
    server.answer = [*whole[:2], None]
    with pytest.raises(ModelError, match="ต่อ http.* ไม่ได้"):
        load("qwen3.6", f"{server.url}/v1").ask("sys", MESSAGES)
    server.answer = []
    with pytest.raises(ModelError, match="ไม่มีข้อความ"):
        load("qwen3.6", f"{server.url}/v1").ask("sys", MESSAGES)


@pytest.mark.parametrize("name", ["reasoning_content", "reasoning"])
def test_an_answer_left_behind_in_the_thinking_is_found(server, name):
    thoughts = "ลอง ```bash\nrm -rf /\n``` ดีไหม ไม่ดี\n\nอ่านไฟล์ก่อน\n```bash\ncat a.py\n```\n"
    server.answer = answer("", **{name: thoughts})
    reply = load("qwen3.6", f"{server.url}/v1").ask("sys", MESSAGES)
    assert reply.text == "อ่านไฟล์ก่อน\n\n```bash\ncat a.py\n```"
    # ถ้ามันตอบจริงด้วย ความคิดไม่เกี่ยว
    server.answer = answer("TASK_DONE", **{name: thoughts})
    assert load("qwen3.6", f"{server.url}/v1").ask("sys", MESSAGES).text == "TASK_DONE"


@pytest.mark.parametrize(
    ("thoughts", "meant"),
    [
        ("```bash\nls\n```\nหรือจะดูอย่างอื่นก่อนดี", ""),
        ("น่าจะ TASK_DONE\nแต่ขอดูอีกที", ""),
        (
            "คิดนาน\n\nเทสต์พร้อมแล้ว\n\nTEST: pytest\nTASK_DONE",
            "เทสต์พร้อมแล้ว\n\nTEST: pytest\nTASK_DONE",
        ),
        ("", ""),
    ],
)
def test_only_an_answer_at_the_very_end_counts(thoughts, meant):
    assert unsaid(thoughts) == meant


def call(command, number="1"):
    function = {"name": "bash", "arguments": json.dumps({"command": command})}
    return {"index": 0, "id": number, "type": "function", "function": function}


def converse(model, limit=9):
    """คุยจนมันบอกว่าเสร็จ คืนคำสั่งที่ถูกรัน"""
    ran = []

    def run(command):
        ran.append(command)
        return CommandResult(0, f"ผลของ {command.strip()}")

    done = solve("งาน", model, run, check, system="sys", meter=Meter(10**9), max_steps=limit)
    assert done.solved
    return ran


def check(text):
    return SimpleNamespace(ok="TASK_DONE" in text, output="ยังไม่เสร็จ", ignored=())


def test_an_agent_model_calls_bash_and_gets_its_own_words_back(server):
    first = {**call("ls"), "id": "a"}, {**call("cat x"), "index": 1, "id": "b"}
    turns = iter(
        [
            answer("ดูก่อน", tool_calls=first, reasoning_content="คิดอยู่"),
            answer("", reasoning_content="ลืมตอบ"),
            answer("แก้แล้ว\nTASK_DONE"),
        ]
    )
    server.answer = lambda body: next(turns)
    model = load("qwen4", f"{server.url}/v1")
    assert model.manner is TOOL and "tool `bash`" in TOOL.again
    assert converse(model) == ["ls\ncat x\n"]
    _, task, spoke, other, result, empty, told = server.body["messages"]
    assert task == {"role": "user", "content": "งาน"}
    assert (spoke["content"], spoke["reasoning_content"]) == ("ดูก่อน", "คิดอยู่")
    assert [part["id"] for part in spoke["tool_calls"]] == ["a", "b"]
    assert spoke["tool_calls"][0]["function"] == {"name": "bash", "arguments": '{"command": "ls"}'}
    assert (other["role"], other["tool_call_id"]) == ("tool", "a")
    assert (result["role"], result["tool_call_id"]) == ("tool", "b")
    assert result["content"] == "exit code: 0\nผลของ ls\ncat x"
    # คำตอบว่างไม่มีอะไรให้จำ และคำเตือนต้องบอกให้เรียกเครื่องมือ
    assert empty == {"role": "assistant", "content": "(empty reply)"}
    assert told["role"] == "user" and TOOL.again in told["content"]


def test_a_command_that_was_cut_off_is_not_sent_back(server):
    """เซิร์ฟเวอร์จริงตอบ 500 ทุกครั้งที่เจอคำสั่งครึ่งๆ กลางๆ ในบทสนทนา ทีมนั้นเลยพังไปทั้งทีม"""
    half = call("cat > a.py")
    half["function"]["arguments"] = half["function"]["arguments"][:-2]
    turns = iter([answer("เขียนก่อน", tool_calls=[half]), answer("TASK_DONE")])
    server.answer = lambda body: next(turns)
    assert converse(load("qwen4", f"{server.url}/v1")) == []
    *_, spoke, told = server.body["messages"]
    assert spoke == {"role": "assistant", "content": "เขียนก่อน"}
    assert "cut off" in told["content"] and TOOL.again in told["content"]


def test_counting_for_ever_is_a_loop_too(server):
    rows = "".join(f'"แก้ว","{number}","{number + 4}"\\n' for number in range(2000))
    endless = call(rows)
    parts = [endless["function"]["arguments"][at : at + 3] for at in range(0, len(rows), 3)]
    pieces = [{**endless, "function": {"name": "", "arguments": part}} for part in parts]
    server.answer = answer("แต่งข้อมูล", tool_calls=pieces)
    reply = load("qwen4", f"{server.url}/v1").ask("sys", MESSAGES)
    assert (reply.text, reply.cut) == ("แต่งข้อมูล", True) and reply.usage.output < 2000
    few = "".join(f"{number} คูณ 7 ได้ {number * 7}\n" for number in range(60))
    server.answer = answer(few)
    assert load("qwen4", f"{server.url}/v1").ask("sys", MESSAGES).text == few.strip()


def test_a_long_conversation_loses_its_thoughts_first(server):
    server.answer = answer("ลอง", tool_calls=[call("ls")], reasoning_content="คิดนาน")
    model, bodies = load("qwen4", f"{server.url}/v1"), []

    def play(body):
        bodies.append(body["messages"])
        thinks = any("reasoning_content" in message for message in body["messages"])
        server.status = 400 if thinks else 200
        if thinks:
            return {"error": {"message": "exceeds the available context size"}}
        said = {"tool_calls": [call("ls")]} if len(body["messages"]) < 4 else {}
        return answer("" if said else "TASK_DONE", reasoning_content="คิดนาน", **said)

    server.answer = play
    assert converse(model) == ["ls\n"]
    assert [len(messages) for messages in bodies] == [2, 4, 4]


def test_a_server_without_tools_gets_plain_text(server):
    server.tools = False
    turns = iter([answer("ดูก่อน\n```bash\nls\n```"), answer("TASK_DONE")])
    server.answer = lambda body: next(turns)
    model = load("old", f"{server.url}/v1")
    assert model.manner is PLAIN
    assert converse(model) == ["ls\n"]
    assert "tools" not in server.body
    assert [message["role"] for message in server.body["messages"][2:]] == ["assistant", "user"]


def test_a_server_that_is_not_there_is_told_apart():
    with pytest.raises(ModelError, match="ต่อ http.* ไม่ได้"):
        load("x", "http://127.0.0.1:9/v1")


XML = """ขอดูไฟล์ก่อน<tool_call><function=bash><parameter=command>
ls shop
cat a.py
</parameter></function></tool_call>"""


@pytest.mark.parametrize(
    ("content", "calls", "command"),
    [
        (XML, (), "ls shop\ncat a.py\n"),
        ('<tool_call>{"name": "bash", "arguments": {"command": "ls"}}</tool_call>', (), "ls\n"),
        ("", ['{"cmd": "echo \'```\'"}'], "echo '```'\n"),
        ("", ['{"cmd": ["bash", "-lc", "ls -R"]}'], "ls -R\n"),
        ("", ['{"cmd": ["cat", "a b.py"]}'], "cat 'a b.py'\n"),
        (XML + XML, (), "ls shop\ncat a.py\n" * 2),
        ("<think>```bash\nrm -rf /\n```</think>```bash\nls\n```", (), "ls\n"),
        ("คิดก่อน\n```bash\nrm -rf /\n```\n</think>\n\n```bash\nls\n```", (), "ls\n"),
    ],
)  # fmt: skip
def test_models_that_call_a_tool_by_habit_are_understood(content, calls, command):
    text = plain(content, calls)
    assert [match.group(2) for match in BLOCK.finditer(text)] == [command]
    assert "tool_call" not in text


@pytest.mark.parametrize(
    "call",
    [
        '<tool_call>{"name": "write_file", "arguments": {"path": "a", "text": "b"}}</tool_call>',
        "<tool_call>[1, 2]</tool_call>",
        '<tool_call>{"arguments": "ls"}</tool_call>',
        '<tool_call>{"name": "python", "arguments": {"code": "import os"}}</tool_call>',
    ],
)
def test_other_tools_are_sent_back(call):
    assert not BLOCK.search(plain(call)) and plain(call) == call
