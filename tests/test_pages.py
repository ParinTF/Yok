"""ตัวเดินดูเว็บและตัวเทียบคำตอบ ลองกับเซิร์ฟเวอร์เล็กๆ ในเครื่อง ไม่ต้องใช้ Docker"""

import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs

import pytest

from yok.pages.browser import Browser, Page, local, parse
from yok.pages.compare import blend, describe, difference, explain, settle
from yok.pages.crawl import MOST_REQUESTS, SAME_SHAPE, crawl
from yok.pages.hints import CLUES, NOTES, hints

JSON = "application/json; charset=utf-8"
HTML = "text/html; charset=utf-8"


def answer(body, kind=HTML, status=200, hops=(), cookies=(), **headers):
    """คำตอบในรูปที่เทียบกันได้ เหมือนที่ Browser คืนมา"""
    named = {name.replace("_", "-"): value for name, value in headers.items()}
    data = body if isinstance(body, bytes) else body.encode()
    return describe(hops, status, {"content-type": kind, **named}, data, cookies)


# ---- อ่านคำขอ ----


@pytest.mark.parametrize(
    ("request_", "parts"),
    [
        ("/Orders?page=2", ("GET", "/Orders?page=2", "")),
        ("  DELETE /api/orders/7 ", ("DELETE", "/api/orders/7", "")),
        ('POST /api/orders {"qty": 2}', ("POST", "/api/orders", '{"qty": 2}')),
        (
            "FORM /Orders/Create#2 Name=ส้ม โอ&Qty=2",
            ("FORM", "/Orders/Create#2", "Name=ส้ม โอ&Qty=2"),
        ),
    ],
)
def test_requests_are_read_the_way_they_are_written(request_, parts):
    assert parse(request_) == parts


@pytest.mark.parametrize("request_", ["", "none", "GET Orders", "FETCH /x", "https://example.com/"])
def test_unreadable_request_says_how_to_write_one(request_):
    with pytest.raises(ValueError, match=r"Write it like GET /Orders\?page=2"):
        parse(request_)


@pytest.mark.parametrize(
    ("link", "path"),
    [
        ("Edit?id=1#top", "/orders/Edit?id=1"),
        ("../", "/"),
        ("https://localhost", "/"),
        ("https://example.com/x", None),
        ("mailto:a@b.c", None),
        ("javascript:void(0)", None),
        ("http://[bad", None),
    ],
)
def test_only_links_inside_the_site_are_followed(link, path):
    assert local("/orders/list", link) == path


# ---- อ่านฟอร์ม ----

FORM = """
<form method="post" action="/save?from=form">
  <input type="hidden" name="key" value="k1">
  <input name="name" maxlength="4">
  <input name="code" data-val-length-min="8">
  <input name="old" value="เดิม">
  <input name="due" type="date">
  <input name="qty" type="number" min="5">
  <input name="price" data-val-number="ต้องเป็นตัวเลข">
  <input name="agree" type="checkbox"> <input name="news" type="checkbox" checked>
  <input name="part" type="checkbox" value="1"> <input name="part" type="checkbox" value="2">
  <input name="pay" type="radio" value="cash"> <input name="pay" type="radio" value="card">
  <input name="send" type="radio" value="post" checked> <input name="send" type="radio" value="x">
  <input name="off" disabled> <input type="file" name="photo"> <input type="reset">
  <select name="kind"><option value="">เลือก</option><option value="b">หนังสือ</option></select>
  <select name="size"><option>เล็ก</option><option selected> ใหญ่ </option></select>
  <textarea name="note">
</textarea>
  <button name="go" value="yes">อนุมัติ</button>
  <button name="go" value="no" formaction="/reject">ไม่อนุมัติ</button>
</form>
<form action="/search"><input name="q"><input type="submit"></form>
"""


def test_a_form_is_sent_the_way_a_browser_would():
    page = Page("/new", FORM)
    approve, reject = page.forms
    assert dict(approve.values()) == {
        "key": "k1", "name": "", "code": "", "old": "เดิม", "due": "", "qty": "", "price": "",
        "news": "on", "send": "post", "kind": "", "size": "ใหญ่", "note": "", "go": "yes",
    }  # fmt: skip
    assert approve.blanks() == [
        ("name", "ทดสอ"), ("code", "ทดสอบกกก"), ("due", "2026-01-15"), ("qty", "5"), ("price", "1"),
        ("kind", "b"), ("note", "ทดสอบ"), ("agree", "on"), ("part", "1"), ("part", "2"),
        ("pay", "cash"),
    ]  # fmt: skip
    verb, path, body, _ = reject.submit("/new", [("name", "ก"), ("extra", "x")])
    sent = parse_qs(body.decode())
    assert (verb, path) == ("POST", "/reject")
    assert (sent["go"], sent["key"], sent["name"], sent["extra"]) == (["no"], ["k1"], ["ก"], ["x"])
    assert [form.action for form in page.searches] == ["/search"]


def test_upload_form_keeps_its_own_encoding():
    text = '<form method="post" enctype="multipart/form-data"><input name="a" value="ก"></form>'
    _, path, body, kind = Page("/new", text).forms[0].submit("/new")
    assert path == "/new" and kind.startswith("multipart/form-data; boundary=")
    assert 'name="a"\r\n\r\nก\r\n' in body.decode()


# ---- เดินดูทั้งเว็บ ----


class Shop(BaseHTTPRequestHandler):
    """ร้านจำลองที่ต้องเข้าระบบก่อนถึงเห็นรายการของ"""

    def log_request(self, *_):
        pass

    def do_GET(self):
        path = self.path.partition("?")[0]
        if path == "/":
            return self.reply(200, '<a href="/login">เข้าระบบ</a> <a href="/broken">พัง</a>')
        if path == "/login":
            form = '<input type="hidden" name="key" value="k1"><input name="user"><button>'
            return self.reply(200, f'<form method="post">{form}</form>')
        if path == "/broken":
            said = "fail: Shop\n  A.SqlException (0x80131904): พัง\n   at A()\n"
            self.server.log.write_bytes(said.encode())
            return self.reply(500, "")
        if "user=" not in self.headers.get("Cookie", ""):
            return self.reply(302, "", Location=f"/login?back={path}")
        if path == "/items":
            links = "".join(f'<a href="/items/{number}">{number}</a>' for number in range(1, 9))
            return self.reply(200, f'<a href="/logout">ออก</a>{links}')
        if path == "/logout":
            return self.reply(302, "", Location="/", **{"Set-Cookie": "user=; max-age=0"})
        self.reply(200, f"<p>{path}</p>")

    def do_POST(self):
        size = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(size).decode()
        if self.path == "/echo":
            return self.reply(200, f"{self.headers['Content-Type']} {body}", kind="text/plain")
        form = parse_qs(body)
        if form.get("key") != ["k1"]:
            return self.reply(400, "")
        if not form.get("user"):
            return self.reply(200, "<p>กรอกชื่อก่อน</p>")
        self.reply(302, "", Location="/items", **{"Set-Cookie": "user=1; path=/"})

    def reply(self, status, body, kind=HTML, **headers):
        self.send_response(status)
        self.send_header("Content-Type", kind)
        for name, value in headers.items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body.encode())


@pytest.fixture
def browser(tmp_path):
    server = ThreadingHTTPServer(("127.0.0.1", 0), Shop)
    server.log = tmp_path / "log.txt"
    server.log.touch()
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield Browser(server.server_port, server.log)
    server.shutdown()
    server.server_close()


def test_the_browser_logs_in_and_stays_logged_in(browser):
    assert browser.visit("GET /items")["path"] == ["302 to /login?back=/items", "200"]
    assert "กรอกชื่อก่อน" in "".join(browser.visit("FORM /login")["body"])
    inside = browser.visit("FORM /login user=ก")
    assert inside["path"] == ["302 to /items", "200"]
    assert "cookie: user; path=/" in inside["head"]  # ได้มาจากหน้าที่แค่ผ่าน ไม่ใช่หน้าสุดท้าย
    assert browser.visit("GET /items/3")["body"] == ["<p>/items/3</p>"]
    assert "cookie: user; removed" in browser.visit("GET /logout")["head"]
    assert browser.visit("GET /items/3")["path"][0].startswith("302 to /login")


def test_the_body_says_what_kind_of_request_it_is(browser):
    said = [browser.visit(f"POST /echo {body}")["body"] for body in ('{"a": 1}', "<a/>", "a=1")]
    assert said == [
        ['application/json {"a": 1}'],
        ["text/xml <a/>"],
        ["application/x-www-form-urlencoded a=1"],
    ]


def test_requests_that_cannot_be_answered_are_still_recorded(browser):
    assert "(form 2 is not on this page)" in browser.visit("FORM /login#2")["path"]
    assert browser.visit("GET /broken")["error"] == "A.SqlException (0x80131904): พัง\nat A()"
    nobody = Browser(1).visit("GET /")
    assert nobody["status"] == 0 and nobody["path"][0].startswith("no answer")


def test_the_whole_site_is_walked_and_logout_comes_last(browser):
    pages, finished = crawl(browser)
    asked = [page["request"] for page in pages]
    assert finished and asked[:3] == ["GET /", "GET /login", "GET /broken"]
    assert asked[3:5] == ["FORM /login", "FORM /login user=ทดสอบ"]
    # รายการของมีแปดชิ้น ดูแค่บางชิ้นพอ
    assert asked[5:-1] == [f"GET /items/{number}" for number in range(1, SAME_SHAPE + 1)]
    assert asked[-1] == "GET /logout"


def test_guesses_are_tried_last_and_only_real_ones_are_kept(browser):
    guesses = ["GET /items", "GET /items/9", "GET /hidden", "GET /broken?again=1", "GET /log-off"]
    asked = [page["request"] for page in crawl(browser, guesses=guesses)[0]]
    # /items เคยไปแล้วหลังเข้าระบบ แต่ไม่เคยขอตรงๆ ส่วน /items/9 เป็นหน้าแบบที่ดูมาพอแล้ว
    assert asked[-3:] == ["GET /items", "GET /hidden", "GET /logout"]


def test_walking_stops_at_the_limit_and_says_so(browser, monkeypatch):
    monkeypatch.setattr("yok.pages.crawl.MOST_REQUESTS", 2)
    pages, finished = crawl(browser, ["GET /items"])
    assert [page["request"] for page in pages] == ["GET /items", "GET /"] and not finished
    assert MOST_REQUESTS > 100


# ---- เทียบคำตอบ ----


@pytest.mark.parametrize(
    ("old", "new"),
    [
        (answer('<p class="b a">ยืม</p>'), answer('<p class="a b">&#xE22;&#xE37;&#xE21;</p>')),
        (answer("<b>1</b>\n\n  <i>2</i>"), answer("<b>1</b>\r\n<i>2</i>")),
        (
            answer("<form></form>"),
            answer('<form><input name="__Invariant" type="hidden" value="Qty" /></form>'),
        ),
        (answer('{"a": 1, "b": [2]}', JSON), answer('{"b":[2],"a":1}', JSON)),
        (answer("x()", "application/javascript"), answer("x()", "text/javascript")),
        (answer("x", date="1", server="a"), answer("x", date="2", server="b")),
        (
            answer("", cookies=[".AspNetCore.Antiforgery.a1=x; path=/; httponly"]),
            answer("", cookies=[".AspNetCore.Antiforgery.b2=y; HttpOnly; path=/"]),
        ),
        (
            answer("", cookies=["user=x; expires=Sun, 27 Dec 2026 10:00:00 GMT"]),
            answer("", cookies=["user=y; expires=Sun, 27 Dec 2026 10:00:07 GMT"]),
        ),
        (
            answer("", status=404, cache_control="no-cache"),
            answer("", status=404, cache_control="no-cache,no-store"),
        ),
    ],
)
def test_differences_nobody_can_notice_are_left_out(old, new):
    assert difference(old, new) == ""


@pytest.mark.parametrize(
    ("old", "new", "shown"),
    [
        (answer("<p>2570</p>"), answer("<p>2027</p>"), "-<p>2570</p>\n+<p>2027</p>"),
        (
            answer('{"a": 1200.50}', JSON),
            answer('{"a": 1200.5}', JSON),
            '-"a": 1200.50\n+"a": 1200.5',
        ),
        (answer("x"), answer("x", status=404), "-200\n+404"),
        (answer("", hops=["302 to /a"]), answer("", hops=["302 to /b"]), "-302 to /a\n+302 to /b"),
        (
            answer("x", cache_control="public"),
            answer("x", cache_control="no-store"),
            "-cache-control: public\n+cache-control: no-store",
        ),
        (
            answer("", cookies=["user=x; path=/; samesite=lax"]),
            answer("", cookies=["user=x; path=/; samesite=strict"]),
            "-cookie: user; path=/; samesite=lax\n+cookie: user; path=/; samesite=strict",
        ),
        (answer("a<br>\nb"), answer("a<br>"), "-b"),
        (answer("&lt;b&gt;"), answer("<b>"), "-&lt;b&gt;\n+<b>"),
    ],
)
def test_differences_that_matter_are_shown(old, new, shown):
    assert difference(old, new) == shown


def test_files_are_compared_byte_by_byte():
    old, new = answer(b"\x89PNG1", "image/png"), answer(b"\x89PNG2", "image/png")
    assert difference(old, old) == "" and "5 bytes, sha256" in difference(old, new)


def test_what_changes_by_itself_is_not_compared():
    page = "<p>เปิด 27/12/2569 {}</p>\n<input value='{}'>"
    old = blend(answer(page.format("9:00:00", "k-1")), answer(page.format("10:11:12", "k-2")))
    assert difference(old, answer(page.format("9:00:05", "k-77"))) == ""
    # เวลาไม่ต้องตรง แต่วันที่กับรูปแบบต้องเหมือนเดิม
    assert "+<p>เปิด 27/12/2026" in difference(
        old, answer(page.format("9:00:05", "k").replace("2569", "2026"))
    )
    assert "[varies]" in difference(old, answer(page.format("9:00 น.", "k")))


def test_the_same_difference_is_always_written_the_same_way():
    page = "<p>{} เวลา {} รหัส {}</p>"
    old = blend(answer(page.format(2570, "9:00", "a")), answer(page.format(2570, "10:11", "b")))

    def told(*keys):
        first, second = (answer(page.format(2027, "9:00", key)) for key in keys)
        return difference(old, settle(first, second))

    assert told("c", "d") == told("e", "f")
    assert told("c", "d").endswith("+<p>2027 เวลา 9:00 รหัส [varies]</p>")
    # จำนวนบรรทัดไม่นิ่ง ก็ยังต้องบอกได้ว่าต่างตรงไหน
    assert difference(answer("a"), settle(answer("b\nc"), answer("b"))) == "-a\n+b\n+c"


def test_a_page_that_is_never_the_same_is_compared_as_far_as_possible():
    old = blend(answer("a\nb"), answer("a"))
    assert difference(old, answer("ไม่เหมือนเลย")) == ""
    assert difference(old, answer("a", status=500)).startswith("-200\n+500")


def test_the_same_change_on_many_pages_is_told_once():
    crash = {**answer("", status=500), "error": "System.X: พัง"}
    results = [
        {"request": f"GET /{number}", "diff": difference(answer(str(number)), crash)}
        for number in range(50)
    ]
    told = explain("netcoreapp3.1", [results, [{"request": "GET /ok", "diff": ""}]])
    assert told.startswith("1 of 51 requests get the same answer as on netcoreapp3.1.")
    assert told.count("System.X: พัง") == 1 and "(and 10 more with the same change)" in told


def test_known_causes_are_told_where_they_show_up():
    listed = NOTES.read_text(encoding="utf-8")
    assert all(listed.count(f"\n- {start}") == 1 for start in CLUES)

    date = '-<input type="date" value="2570-01-04" />\n+<input type="date" value="2027-01-04" />'
    assert "AddViewOptions(options" in hints(f"GET /Borrow/4\n{date}")
    required = '-<input name="Note" />\n+<input name="Note" data-val-required="The Note field" />'
    assert "Leave Nullable off" in hints(required)
    assert hints(required.replace("-<input name", "-<input required name")) == ""
    assert "Pre10TimeZone" not in hints("GET /x\n-200\n+401") and "redirect" in hints("+401")
    late = "GET /api/loans?from=2026-01-02T03:04:05Z\n-[1]\n+[2]"
    assert "DateTimeModelBinderProvider" in hints(late)
    assert "TrustServerCertificate" in hints("The certificate chain was issued by an authority")
    assert hints("11 of 11 requests get the same answer as on netcoreapp3.1.") == ""


def test_a_long_line_is_cut_down_to_the_part_that_changed():
    old, new = "<p>" + "ก" * 500 + "{}" + "ข" * 500 + "</p>", ""
    new = old.format("2027")
    shown = difference(answer(old.format("2570")), answer(new)).splitlines()
    assert all(len(line) < 260 for line in shown)
    assert "2570" in shown[0] and "2027" in shown[1]
