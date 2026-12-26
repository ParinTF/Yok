"""หน้าเว็บต้องอ่านงานที่กำลังเขียนอยู่ได้ และไม่ปล่อยให้ใครอ่านของนอกโฟลเดอร์งาน"""

import http.client
import json

import pytest

from yok import web


@pytest.fixture
def runs(tmp_path):
    out = tmp_path / "runs"
    for name in ("1-เก่า", "2-ใหม่"):
        (out / name).mkdir(parents=True)
        start = {"t": 0, "actor": "job", "event": "start", "bug": name, "started": "2026-12-26"}
        step = {"t": 1, "actor": "fixer-1", "event": "reply", "text": "</script><b>"}
        lines = [json.dumps(event, ensure_ascii=False) for event in (start, step)]
        (out / name / "trace.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (tmp_path / "secret.txt").write_text("x")
    return out


@pytest.fixture
def ask(runs):
    server = web.start(runs, 0)

    def get(path, host=None):
        connection = http.client.HTTPConnection("127.0.0.1", server.server_port)
        connection.request("GET", path, headers={"Host": host} if host else {})
        answer = connection.getresponse()
        return answer.status, answer.read().decode()

    yield get
    server.shutdown()


def test_lists_newest_first_and_reads_on_from_where_it_stopped(ask, runs):
    assert [run["id"] for run in json.loads(ask("/api/runs")[1])] == ["2-ใหม่", "1-เก่า"]
    link = "/api/runs/2-%E0%B9%83%E0%B8%AB%E0%B8%A1%E0%B9%88"
    assert [event["t"] for event in json.loads(ask(link)[1])] == [0, 1]
    with (runs / "2-ใหม่" / "trace.jsonl").open("a", encoding="utf-8") as trace:
        trace.write('{"t": 2}\n{"t": 3, "half')
    assert json.loads(ask(f"{link}?after=2")[1]) == [{"t": 2}]


def test_serves_only_this_machine_and_only_runs(ask):
    assert ask("/")[0] == 200
    assert ask("/", host="evil.example:8765")[0] == 403
    assert ask("/", host="localhost:8765")[0] == 200
    for path in ("/api/runs/..%2Fsecret.txt", "/api/runs/..", "/../secret.txt", "/api/nothing"):
        assert ask(path)[0] == 404


def test_single_file_cannot_be_broken_out_of(runs):
    html = web.single_file(runs / "2-ใหม่")
    assert "</script><b>" not in html and "\\u003c/script>\\u003cb>" in html
    assert html.count("</script>") == 1 and "@font-face" in html


def test_takes_another_port_when_busy(runs):
    first = web.start(runs, 0)
    second = web.start(runs, first.server_port)
    assert second.server_port != first.server_port
    first.shutdown()
    second.shutdown()
