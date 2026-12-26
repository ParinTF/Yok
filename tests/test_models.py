"""ยิงตัวต่อโมเดลใส่เซิร์ฟเวอร์จำลองในเครื่อง เพื่อเช็กว่าส่งและอ่านข้อมูลถูกรูป"""

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from yok.loop import Usage
from yok.models import Claude, ModelError, OpenAICompatible, load


@pytest.fixture
def server():
    """เซิร์ฟเวอร์ที่ตอบตาม state.answer และจำคำขอล่าสุดไว้"""

    class State:
        status, answer, path, body = 200, {}, None, None

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            State.path = self.path
            State.body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            payload = json.dumps(State.answer).encode()
            self.send_response(State.status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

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


def test_claude_without_key_explains_what_to_do(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_AUTH_TOKEN", raising=False)
    with pytest.raises(ModelError, match="ANTHROPIC_API_KEY"):
        load("claude-sonnet-5-6", None)


def answer(text, usage=None):
    return {
        "id": "1",
        "object": "chat.completion",
        "created": 1,
        "model": "qwen3-14b",
        "choices": [
            {
                "index": 0,
                "finish_reason": "stop",
                "message": {"role": "assistant", "content": text},
            }
        ],
        "usage": usage,
    }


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
    }
    assert reply.text.strip() == "TASK_DONE"
    assert reply.usage == Usage(input=40, cache_read=60, output=9)


def test_openai_compatible_drops_thinking_that_was_cut_off(server):
    server.answer = answer("<think>\n```bash\nrm -rf /\n```\nยังคิดไม่จบ")
    reply = load("qwen3-14b", f"{server.url}/v1").ask("sys", MESSAGES)
    assert reply.text == ""
    assert reply.usage == Usage()
