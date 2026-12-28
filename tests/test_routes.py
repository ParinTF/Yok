"""เดาที่อยู่จากโค้ดของเว็บ โดยไม่ต้องรันอะไร"""

import pytest

from yok.demo import EXAMPLES
from yok.routes import guess


def controller(attributes, body, name="Orders"):
    return f"""namespace Shop {{
    /// <summary>[Route("api/old")] อันนี้เป็นแค่คำอธิบาย</summary>
    {attributes}
    public class {name}Controller : ControllerBase
    {{
        private readonly ShopDb _db;
        public {name}Controller(ShopDb db) => _db = db;
        {body}
    }}
}}"""


LIST = "public IActionResult List() => Ok();"
ID = '[HttpGet("{id:int}")]\npublic Order Get(int id) { }'
FIND = "public IActionResult Find({}) {{ }}"


@pytest.mark.parametrize(
    ("attributes", "body", "paths"),
    [
        ('[ApiController]\n[Route("api/a")]', "[HttpGet]\npublic List<A> Get() { }", ["/api/a"]),
        ('[Route("api/[controller]")]', ID, ["/api/Orders/1"]),
        ('[Route("api/[controller]/[action]")]', "[HttpGet]\n" + LIST, ["/api/Orders/List"]),
        ('[Route("api/orders")]', '[HttpGet("/health")]\n' + LIST, ["/health"]),
        # แบบเดิมที่ไม่เขียนที่อยู่ไว้ ใช้ชื่อ controller กับชื่อเมธอด
        ("", LIST, ["/Orders/List"]),
        ("", "public async Task<IActionResult> ListAsync() { }", ["/Orders/List"]),
        ('[Area("Admin")]', LIST, ["/Admin/Orders/List"]),
        ("", '[ActionName("all")]\n' + LIST, ["/Orders/all"]),
        # ช่องที่ต้องใส่ถึงจะใส่ให้
        ("", FIND.format("int page, string q, int? size, int top = 5"), ["/Orders/Find?page=1"]),
        ("", FIND.format("[FromServices] X x, [FromQuery] int id"), ["/Orders/Find?id=1"]),
        ('[Route("a")]', '[HttpGet("{day?}")]\npublic IActionResult Get(string day) { }', ["/a"]),
        # ที่เดาไม่ได้หรือไม่ใช่ GET
        ("", "[HttpPost]\n" + LIST, []),
        ("", "[Authorize, HttpDelete]\n" + LIST, []),
        ("", "[NonAction]\n" + LIST, []),
        ("[Route(Paths.Orders)]", "[HttpGet]\n" + LIST, []),
        ('[Route("a")]', '[HttpGet("{key:guid}")]\npublic IActionResult Get(Guid key) { }', []),
        ("", "private IActionResult List() => Ok();\nprotected void Save() { }", []),
    ],
)  # fmt: skip
def test_controllers_say_where_they_answer(tmp_path, attributes, body, paths):
    (tmp_path / "Orders.cs").write_text(controller(attributes, body), encoding="utf-8-sig")
    assert guess(tmp_path) == [f"GET {path}" for path in paths]


@pytest.mark.parametrize(
    ("file", "directive", "path"),
    [
        ("Pages/Index.cshtml", "@page", "/"),
        ("Web/Pages/Orders/Index.cshtml", "@page", "/Orders"),
        ("Pages/Orders/Edit.cshtml", '@page "{id:int}"', "/Orders/Edit/1"),
        ("Pages/Orders/List.cshtml", '@page "{page?}"', "/Orders/List"),
        ("Pages/Deep/Help.cshtml", '@page "/help"', "/help"),
        ("Areas/Admin/Pages/Users.cshtml", "@page", "/Admin/Users"),
        ("Pages/Error.cshtml", "@page", None),
        ("Pages/_Layout.cshtml", "<html>", None),
        ("Views/Home/Index.cshtml", "@model X", None),
    ],
)
def test_pages_are_found_even_without_a_link(tmp_path, file, directive, path):
    page = tmp_path / file
    page.parent.mkdir(parents=True)
    page.write_text(f"{directive}\n<p>หน้า</p>", encoding="utf-8")
    assert guess(tmp_path) == ([f"GET {path}"] if path else [])


def test_handlers_that_scripts_call_are_found_too(tmp_path):
    (tmp_path / "Pages").mkdir()
    (tmp_path / "Pages" / "Stock.cshtml").write_text("@page\n@model StockModel", encoding="utf-8")
    (tmp_path / "Pages" / "Stock.cshtml.cs").write_text(
        """public class StockModel : PageModel {
            public async Task OnGetAsync() { }
            public JsonResult OnGetItems(int kind, string q) => new JsonResult(1);
            public async Task<IActionResult> OnGetLowAsync() { }
            // public JsonResult OnGetOld() => null;
            public IActionResult OnPostSave() { }
        }""",
        encoding="utf-8",
    )
    found = ["/Stock", "/Stock?handler=Items&kind=1", "/Stock?handler=Low"]
    assert guess(tmp_path) == [f"GET {path}" for path in found]


def test_examples():
    leave = {"/", "/Leave/1", "/New", "/People"}
    assert {request[4:] for request in guess(EXAMPLES / "leave-desk")} == leave
    # ที่อยู่ของ API อยู่ในค่าคงที่ อ่านแบบนี้ไม่เจอ ต้องให้ตัวจับผิดอ่านเอง
    assert {request[4:] for request in guess(EXAMPLES / "loan-desk")} == {
        "/",
        "/Borrow/1",
        "/Loans",
    }
