"""ส่วนที่คุยกับ SQL Server ลองกับเซิร์ฟเวอร์ปลอม ส่วนตัวจริงอยู่ใน test_upgrade ที่ต้องต่อเน็ต"""

import json
import socket
import struct
import threading

import pytest

from yok.demo import EXAMPLES
from yok.dotnet import databases
from yok.pages import connections
from yok.pages.databases import Databases, _sorted
from yok.pages.sql import SqlError, SqlServer
from yok.session import JobError
from yok.sqlserver import read_script

LOCAL = r"Server=(localdb)\mssqllocaldb;Database=Shop;Trusted_Connection=True"
LOCAL += ";MultipleActiveResultSets=true"


@pytest.mark.parametrize(
    ("value", "name"),
    [
        (LOCAL, "Shop"),
        ("Data Source=HR-SQL01,1433; Initial Catalog = Leave Db ;User ID=a;Password=b", "Leave Db"),
        ("server=.;database='a;b';Integrated Security=SSPI", "a;b"),
        ("Data Source=app.db", ""),
        ("Host=db;Database=shop;Username=a;Password=b", ""),
        ("Server=db;Port=3306;Database=shop;Uid=a;Pwd=b", ""),
        ("https://example.com/?a=b;c=d", ""),
        ("", ""),
    ],
)
def test_knows_a_sql_server_connection_string_when_it_sees_one(value, name):
    assert connections.database(value) == name


def test_only_the_place_and_the_login_are_replaced():
    old = LOCAL + ";Encrypt=False;Application Name=ร้าน"
    assert connections.point(old, "127.0.0.1", "Shop_1", "x") == (
        "Server=127.0.0.1;Database=Shop_1;User Id=sa;Password=x;"
        "MultipleActiveResultSets=true;Encrypt=False;Application Name=ร้าน;"
    )


def test_settings_are_changed_inside_the_files_and_nothing_else_moves(tmp_path):
    settings = tmp_path / "appsettings.json"
    text = """{
  // เครื่องจริงอยู่ที่บริษัท
  "Db": {"Main": %s, "Cache": "Data Source=cache.db"},
  "Say": "a=b; \\"c\\"",
}"""
    settings.write_text(text % json.dumps(LOCAL), encoding="utf-8-sig")
    (tmp_path / "Shop.deps.json").write_text(json.dumps(LOCAL), encoding="utf-8")
    assert connections.find(tmp_path) == ["Shop"]
    connections.rewrite(tmp_path, lambda value: "Server=x;Database=y")
    assert settings.read_text(encoding="utf-8") == text % '"Server=x;Database=y"'
    assert json.loads((tmp_path / "Shop.deps.json").read_text(encoding="utf-8")) == LOCAL


def test_only_sites_that_use_the_client_need_a_server(tmp_path):
    assert databases(EXAMPLES / "leave-desk", "LeaveDesk.csproj") == ["LeaveDb"]
    assert databases(EXAMPLES / "loan-desk", "LoanDesk.csproj") == []
    (tmp_path / "A.csproj").write_text('<PackageReference Include="System.Data.SqlClient" />')
    assert databases(tmp_path, "A.csproj") == []
    assert databases(tmp_path, "A.csproj", [LOCAL, "Production"]) == ["Shop"]
    # ที่เขียนไว้ในโค้ดเลยเปลี่ยนให้ไม่ได้ ต้องบอกตั้งแต่ต้นว่าต้องทำอะไร
    (tmp_path / "ShopDb.cs").write_text(f'options.UseSqlServer(@"{LOCAL}");', encoding="utf-8")
    with pytest.raises(JobError, match=r"(?s)ShopDb\.cs.*appsettings\.json.*--db none"):
        databases(tmp_path, "A.csproj")
    assert databases(tmp_path, "A.csproj", [LOCAL]) == ["Shop"]


@pytest.mark.parametrize("encoding", ["utf-16", "utf-8-sig", "utf-8", "cp874"])
def test_scripts_from_management_studio_lose_only_what_belongs_to_the_old_machine(
    tmp_path, encoding
):
    file = tmp_path / "database.sql"
    text = (EXAMPLES / "leave-desk" / "database.sql").read_text(encoding="utf-8")
    # Management Studio ขึ้นบรรทัดแบบ Windows
    file.write_text(text, encoding=encoding, newline="\n" if encoding == "utf-8" else "\r\n")
    script = read_script(file)
    assert (script.collation, script.level) == ("Thai_CI_AS", "120")
    assert "FILENAME" not in script.body and "USE [" not in script.body
    assert script.body.count("CREATE TABLE") == 3 and "กำพล ใจดี" in script.body


def test_people_and_their_rights_stay_on_the_old_machine(tmp_path):
    kept = [
        "CREATE TABLE [Users](Id int)",
        "INSERT [Users] VALUES (1)",
        "CREATE VIEW v AS SELECT 1 a",
    ]
    dropped = [
        "/****** Object:  User [app] ******/\nCREATE USER [app] FOR LOGIN [app]",
        "ALTER ROLE [db_owner] ADD MEMBER [app]",
        "EXEC sys.sp_addrolemember N'db_owner', N'app'",
        "EXEC sys.sp_db_vardecimal_storage_format N'Shop', N'ON'",
        "GRANT SELECT ON [Users] TO [app]",
        "ALTER DATABASE [Shop] SET RECOVERY FULL",
    ]
    file = tmp_path / "shop.sql"
    lines = [f"USE [Shop]\n{kept[0]}", *dropped, *kept[1:]]
    file.write_text("\nGO\n".join(lines) + "\nGO\n", encoding="utf-8")
    assert [part.strip() for part in read_script(file).body.split("\nGO\n")] == kept


# ---- โปรโตคอล ----


def packet(line):
    head = line.recv(8, socket.MSG_WAITALL)
    kind, last, size = struct.unpack(">BBH", head[:4])
    return kind, last, line.recv(size - 8, socket.MSG_WAITALL)


def message(line):
    data = b""
    while True:
        kind, last, part = packet(line)
        data += part
        if last:
            return kind, data


def column(size):
    return b"\x81\x01\x00" + bytes(6) + struct.pack("<BH", 0xE7, size) + bytes(5) + b"\x00"


def wide(text, step=4):
    data = text.encode("utf-16-le")
    parts = [data[at : at + step] for at in range(0, len(data), step)]
    chunks = b"".join(struct.pack("<I", len(part)) + part for part in parts)
    return b"\xd1" + struct.pack("<Q", len(data)) + chunks + bytes(4)


DONE = b"\xfd" + bytes(12)
EMPTY = b"\xd2\x01"  # แถวที่ช่องแรกเป็น NULL
INFO = b"\xab" + struct.pack("<H", 5) + b"hello"


def error(text):
    said = text.encode("utf-16-le")
    body = struct.pack("<iBBH", 208, 1, 16, len(text)) + said + bytes(6)
    return b"\xaa" + struct.pack("<H", len(body)) + body


@pytest.fixture
def fake():
    """SQL Server ปลอมที่ตอบตาม fake.answer และจำไว้ว่าถูกถามอะไร"""

    class Fake:
        answer, asked, login = b"", "", b""

        def serve(self, line):
            assert message(line)[0] == 0x12
            line.sendall(struct.pack(">BBHI", 4, 1, 8 + 1, 0) + b"\xff")
            kind, self.login = message(line)
            assert kind == 0x10
            line.sendall(struct.pack(">BBHI", 4, 1, 8 + len(DONE), 0) + DONE)
            kind, batch = message(line)
            self.asked = batch[22:].decode("utf-16-le")
            for at in range(0, len(self.answer), 1000):
                part = self.answer[at : at + 1000]
                last = at + 1000 >= len(self.answer)
                line.sendall(struct.pack(">BBHI", 4, last, 8 + len(part), 0) + part)

    server, fake = socket.create_server(("127.0.0.1", 0)), Fake()

    def accept():
        while True:
            try:
                line, _ = server.accept()
            except OSError:
                return
            with line:
                fake.serve(line)

    threading.Thread(target=accept, daemon=True).start()
    fake.client = SqlServer(server.getsockname()[1], "ลับ-1")
    yield fake
    server.close()


def test_rows_come_back_as_text(fake):
    long = "ยาว" * 5000
    fake.answer = INFO + column(0xFFFF) + wide("ส้ม") + EMPTY + wide(long, 4000) + DONE
    asked = "SELECT 1 -- " + "ก" * 6000
    assert fake.client.run(asked, "Shop") == ["ส้ม", "", long]
    assert fake.asked == asked
    # รหัสผ่านถูกบิดตามที่โปรโตคอลกำหนด ต้องบิดกลับมาได้
    at, size = struct.unpack_from("<HH", fake.login, 44)
    hidden = bytes(b ^ 0xA5 for b in fake.login[at : at + size * 2])
    assert bytes((b << 4 | b >> 4) & 0xFF for b in hidden).decode("utf-16-le") == "ลับ-1"
    assert "Shop".encode("utf-16-le") in fake.login


def test_short_columns_and_errors(fake):
    fake.answer = column(600) + b"\xd1" + struct.pack("<H", 4) + "กข".encode("utf-16-le") + DONE
    assert fake.client.run("x") == ["กข"]
    fake.answer = error("Invalid object name 'T'.") + DONE
    with pytest.raises(SqlError, match="208: Invalid object name 'T'"):
        fake.client.run("x")


# ---- ข้อมูลของแต่ละรอบ ----


class Recorded:
    """จำ SQL ที่ถูกสั่ง แล้วตอบตามคำที่อยู่ในนั้น"""

    def __init__(self, answers):
        self.answers, self.asked = answers, []

    def run(self, sql, database="master"):
        self.asked.append((database, sql))
        return next((rows for word, rows in self.answers.items() if word in sql), [])


def test_every_run_gets_its_own_copy_of_the_first_data():
    data = Databases({"port": 1, "password": "x", "seeds": ["Shop"]}, "run1")
    data._server = server = Recorded({"master_files": ["Shop", "Shop_log"]})
    assert "Database=Shop_run1;" in data.point(LOCAL) and "Database=Shop_run1;" in data.point(LOCAL)
    (_, restore) = [sql for _, sql in server.asked]
    assert "RESTORE DATABASE [Shop_run1] FROM DISK = N'/var/opt/mssql/data/Shop.yok.bak'" in restore
    assert "MOVE N'Shop_log' TO N'/var/opt/mssql/data/Shop_run1_1'" in restore
    assert data.point("เฉยๆ") == "เฉยๆ"
    data.drop()
    assert "DROP DATABASE [Shop_run1]" in server.asked[-1][1]


def test_rows_say_what_the_site_changed():
    data = Databases({"port": 1, "password": "x", "seeds": ["Shop"]}, "run1")
    data._server = server = Recorded(
        {
            "master_files": ["Shop"],
            "DB_ID(N'Shop_run1'))": ["7"],
            "sys.tables": ["dbo.Items", "dbo.__EFMigrationsHistory"],
            "sys.columns": ["int|Id", "datetime|Due", "timestamp|Version", "varbinary|Photo"],
            "FROM [Shop_run1].[dbo].[Items] t EXCEPT": ['{"Id":2}'],
            "FROM [Shop].[dbo].[Items] t EXCEPT": ['{"Id":1}'],
        }
    )
    data.point(LOCAL)
    assert data.changed() == ["dbo.Items"]
    assert data.rows("dbo.Items") == data.rows("Items") == ['{"Id":2}', '(gone) {"Id":1}']
    assert data.rows("dbo.Nothing") is None and data.rows("dbo.__EFMigrationsHistory") is None
    query = next(sql for _, sql in server.asked if "EXCEPT" in sql)
    assert "CONVERT(nvarchar(40), t.[Due], 121) AS [Due]" in query and "HASHBYTES" in query
    assert "Version" not in query


def test_rows_with_random_keys_keep_their_order():
    first, second = "0f8fad5b-d9cb-469f-a165-70867728950e", "f8c3de3d-1fea-4d7c-a8b0-29f63c4c3454"
    rows = [f'{{"Id":"{key}","Name":"{name}"}}' for key, name in ((first, "ข"), (second, "ก"))]
    swapped = [f'{{"Id":"{key}","Name":"{name}"}}' for key, name in ((first, "ก"), (second, "ข"))]
    assert [row[-4:] for row in _sorted(rows)] == [row[-4:] for row in _sorted(swapped)]
