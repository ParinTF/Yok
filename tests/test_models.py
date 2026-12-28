"""ยิงตัวต่อโมเดลใส่เซิร์ฟเวอร์จำลองในเครื่อง เพื่อเช็กว่าส่งและอ่านข้อมูลถูกรูป"""

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from yok.loop import BLOCK, TooLong, Usage
from yok.models import Claude, ModelError, OpenAICompatible, load, plain, unlooped, unsaid


@pytest.fixture
def server():
    """เซิร์ฟเวอร์ที่ตอบตาม state.answer และจำคำขอล่าสุดไว้"""

    class State:
        status, answer, path, body = 200, {}, None, None

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            State.path = self.path
            State.body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            given = State.answer(State.body) if callable(State.answer) else State.answer
            if State.body.get("stream") and State.status == 200:
                return self.stream(given)
            payload = json.dumps(given).encode()
            self.send_response(State.status)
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


def test_a_model_that_only_knows_tools_is_given_one(server):
    function = {"name": "bash", "arguments": '{"command": "ls"}'}
    call = {"index": 0, "id": "1", "type": "function", "function": function}
    model = load("gpt-oss-20b", f"{server.url}/v1")
    bodies = []

    def play(body):
        bodies.append(body)
        return answer("", tool_calls=[call]) if "tools" in body else answer("")

    server.answer = play
    assert BLOCK.findall(model.ask("sys", MESSAGES).text)[0][1] == "ls\n"
    model.ask("sys", MESSAGES)
    # ครั้งแรกถามสองรอบ หลังจากนั้นรู้แล้วว่าต้องบอกเครื่องมือตั้งแต่ต้น
    assert ["tools" in body for body in bodies] == [False, True, True]


def test_an_empty_reply_stays_empty_when_a_tool_does_not_help(server):
    model = load("qwen3.6", f"{server.url}/v1")
    bodies = []
    server.answer = lambda body: bodies.append(body) or answer("")
    assert [model.ask("sys", MESSAGES).text for _ in range(2)] == ["", ""]
    assert ["tools" in body for body in bodies] == [False, True, False]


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
