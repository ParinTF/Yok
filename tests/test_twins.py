"""ค้นที่อื่นที่เขียนแบบเดียวกับที่เพิ่งแก้ ไม่ใช้โมเดล"""

import subprocess

import pytest

from yok import twins


def change(tmp_path, before, after):
    """โค้ดหลังแก้ กับ patch ที่ทำให้เป็นแบบนั้น"""

    def git(*args):
        return subprocess.run(["git", *args], cwd=tmp_path, capture_output=True, check=True).stdout

    git("init", "-q")
    for files in (before, {**before, **after}):
        for name, text in files.items():
            (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
            (tmp_path / name).write_text(text, encoding="utf-8")
        if files is before:
            git("add", "-A")
    git("add", "-A", "-N")
    return {**before, **after}, git("diff").decode()


def same(tmp_path, before, after):
    files, patch = change(tmp_path, before, after)
    return [str(place) for place in twins.similar(files, files.__getitem__, patch)]


def test_finds_the_same_call_in_another_file(tmp_path):
    split = "/** หารบิล */\nexport const each = (total: number) => Math.round(total / 3);\n"
    money = "export const tax = (amount: number) => Math.round(amount * 0.07);\n"
    fixed = money.replace("Math.round(amount * 0.07)", "Math.sign(amount) * Math.round(0.07)")
    before = {"src/money.ts": money, "src/split.ts": split, "src/other.ts": "let page = 1;\n"}
    assert same(tmp_path, before, {"src/money.ts": fixed}) == [
        "src/split.ts:2 export const each = (total: number) => Math.round(total / 3);"
    ]


def test_finds_the_same_number_written_somewhere_else(tmp_path):
    fee = "class Fee\n{\n    public static int For(int total) => total >= 500 ? 0 : 40;\n}\n"
    text = 'class Text\n{\n    public static string Of(int n) => n >= 500 ? "" : "ซื้ออีก";\n}\n'
    before = {"Fee.cs": fee, "Text.cs": text}
    found = same(tmp_path, before, {"Fee.cs": fee.replace("500", "300").replace("40", "30")})
    assert found == ['Text.cs:3 public static string Of(int n) => n >= 500 ? "" : "ซื้ออีก";']


def test_lines_of_the_same_shape_count_too(tmp_path):
    list_ = "export const list = (words) => `/find?q=${words}&page=1`;\n"
    share = "export const share = (text) => `https://line.me/share?text=${text}`;\n"
    fixed = {"list.js": list_.replace("${words}", "${encodeURIComponent(words)}")}
    found = same(tmp_path, {"list.js": list_, "share.js": share}, fixed)
    assert found == [f"share.js:1 {share.strip()}"]


def test_queries_in_long_strings_are_code_too(tmp_path):
    query = 'PAID = """\nSELECT id FROM bills\nWHERE status = 1\n"""\n'
    other = 'LATE = """\nSELECT name FROM bills\nWHERE status = 1 AND due < today\n"""\n'
    fixed = {"a.py": query.replace("status = 1", "status IN (1, 4)")}
    found = same(tmp_path, {"a.py": query, "b.py": other}, fixed)
    assert found == ["b.py:3 WHERE status = 1 AND due < today"]


def test_an_added_line_is_compared_by_its_neighbours(tmp_path):
    book = (
        "class Book:\n"
        "    def add(self, phone, name):\n"
        "        self._names[phone] = name\n"
        "\n"
        "    def remove(self, phone):\n"
        "        del self._names[phone]\n"
    )
    fixed = book.replace(
        "        self._names[phone] = name", "        phone = clean(phone)\n\\g", 1
    )
    fixed = fixed.replace("\\g", "        self._names[phone] = name")
    assert same(tmp_path, {"book.py": book}, {"book.py": fixed}) == [
        "book.py:4 self._names[phone] = name",
        "book.py:7 del self._names[phone]",
    ]


@pytest.mark.parametrize(
    "other",
    [
        "x = 1\n",
        "# round_up(total) อยู่ในคอมเมนต์\n",
        '"""คิดเงิน\n\nround_up(total) อยู่ในคำอธิบาย\n"""\n',
        "from pay import round_up\n",
        "def round_up(value):\n    pass\n",
    ],
)
def test_says_nothing_when_nothing_is_alike(tmp_path, other):
    pay = "from other import round_up\n\nbaht = round_up(total)\n"
    fixed = {"pay.py": pay.replace("round_up(total)", "round_up(max(total, 0))")}
    assert same(tmp_path, {"pay.py": pay, "other.py": other}, fixed) == []


CARDS = """namespace Club;

/// <summary>เลขบัตรพิมพ์มีขีดหรือไม่มีก็ได้</summary>
public static class Cards
{
    /// <summary>เลขบัตรแบบที่ใช้เก็บและเทียบกันทุกที่</summary>
    public static string Normalize(string card) => card.Replace("-", "");

    /// <summary>ไม่มีใครเรียกตัวนี้เลยในตอนนี้</summary>
    public static bool Old(string card) => card == "";
}
"""
NAMES = "var name = _names[Cards.Normalize(card)];\n"


@pytest.mark.parametrize(
    ("added", "expected"),
    [
        ("_points[member] = 1;\n", ["Cards.cs:6 Normalize: เลขบัตรแบบที่ใช้เก็บและเทียบกันทุกที่"]),
        ("_points[Cards.Normalize(member)] = 1;\n", []),
    ],
)
def test_names_helpers_that_new_code_does_not_use(tmp_path, added, expected):
    files, patch = change(tmp_path, {"Cards.cs": CARDS, "Names.cs": NAMES}, {"Points.cs": added})
    found = twins.unused(files, files.__getitem__, patch)
    assert [str(place) for place in found] == expected


def test_big_repositories_are_searched_near_the_change_first(tmp_path, monkeypatch):
    monkeypatch.setattr(twins, "FILES", 2)
    line = "total = with_tax(price)\n"
    before = {"a/far.py": line, "shop/near.py": line, "shop/pay.py": line}
    found = same(tmp_path, before, {"shop/pay.py": "total = with_tax(price) - 1\n"})
    assert found == ["shop/near.py:1 total = with_tax(price)"]


def test_a_new_test_shows_which_files_it_is_about(tmp_path):
    before = {
        "shop/cart.py": "class Cart:\n    def get(self, name): ...\n",
        "shop/pay.go": "func (b *Bill) Total(vat int) int {\n",
        "shop/Stock.cs": "public sealed class Stock\n{\n    public int Get(string name) => 0;\n",
        "web/get.ts": "export async function get(url: string) {}\n",
        "web/price.ts": "export const price = (qty: number) => qty;\n",
        "shop/log.py": "def log(text): ...\n",
    }
    calls = "Cart().get(1); Cart(); price(3); Total(7)\n"
    files, patch = change(tmp_path, before, {"tests/new_test.py": calls})
    del files["tests/new_test.py"]
    # get มีหลายที่ จึงบอกได้น้อยกว่าชื่อที่มีที่เดียว
    found = twins.homes(files, files.__getitem__, patch)
    assert found == ["shop/cart.py", "shop/pay.go", "web/price.ts"]
