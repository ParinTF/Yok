"""อ่านจากไฟล์ใน repo ว่าเว็บอยู่ตรงไหน ใช้รุ่นอะไร ต้องโหลดของจากที่ไหน"""

import json

import pytest

from yok.dotnet import find_site, find_tests, label, restore, sources, without_sdk_pin
from yok.session import JobError

SITE = '<Project Sdk="Microsoft.NET.Sdk.Web"><TargetFramework>{}</TargetFramework></Project>'
LIBRARY = (
    '<Project Sdk="Microsoft.NET.Sdk"><TargetFramework>netstandard2.0</TargetFramework></Project>'
)
TESTS = """<Project Sdk="{}"><TargetFramework>netcoreapp3.1</TargetFramework>
<PackageReference Include="Microsoft.NET.Test.Sdk" />
<ProjectReference Include="..\\{}" /></Project>"""


@pytest.fixture
def repo(tmp_path):
    def make(files):
        for name, text in files.items():
            path = tmp_path / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8-sig")  # Visual Studio ชอบใส่ BOM
        return tmp_path

    return make


def test_finds_the_only_site_and_its_version(repo):
    shop = repo(
        {
            "src/Shop/Shop.csproj": SITE.format("netcoreapp3.1"),
            "src/Core/Core.csproj": LIBRARY,
            # เทสต์แบบเปิดเว็บทั้งตัวใช้ Sdk.Web เหมือนกัน แต่ไม่ใช่เว็บ
            "tests/Web.csproj": TESTS.format("Microsoft.NET.Sdk.Web", "Shop.csproj"),
        }
    )
    assert find_site(shop) == ("src/Shop/Shop.csproj", "netcoreapp3.1")


def test_version_can_be_shared_by_the_whole_repo(repo):
    props = "<Project><TargetFramework>net6.0</TargetFramework></Project>"
    site = '<Project Sdk="Microsoft.NET.Sdk.Web"></Project>'
    shop = repo({"src/Shop/Shop.csproj": site, "src/Directory.Build.props": props})
    assert find_site(shop) == ("src/Shop/Shop.csproj", "net6.0")


def test_asks_which_one_when_there_are_many_sites(repo):
    shop = repo({"A/A.csproj": SITE.format("net5.0"), "B/B.csproj": SITE.format("netcoreapp3.1")})
    with pytest.raises(JobError, match=r"(?s)--project.*A/A\.csproj\nB/B\.csproj"):
        find_site(shop)
    assert find_site(shop, "B/B.csproj") == ("B/B.csproj", "netcoreapp3.1")
    with pytest.raises(JobError, match="ไม่พบ C/C.csproj"):
        find_site(shop, "C/C.csproj")


@pytest.mark.parametrize(
    ("version", "message"),
    [("net10.0", "ใช้ net10.0"), ("netcoreapp2.1", "ใช้ netcoreapp2.1"), ("", "อ่านไม่ออก")],
)
def test_says_which_versions_it_can_move(repo, version, message):
    with pytest.raises(JobError, match=rf"{message} .*\.NET Core 3\.1, \.NET 5,"):
        find_site(repo({"Shop.csproj": SITE.format(version)}))


def test_says_when_there_is_no_site(repo):
    with pytest.raises(JobError, match="ไม่พบเว็บ"):
        find_site(repo({"Core.csproj": LIBRARY}))


def test_uses_the_nearest_solution_that_holds_the_site_and_its_tests(repo):
    shop = repo(
        {
            "All.sln": "Shop.csproj ShopTests.csproj Other.csproj",
            "src/Web.sln": "Shop.csproj",
            "src/Shop/Shop.csproj": SITE.format("netcoreapp3.1"),
            "tests/ShopTests.csproj": TESTS.format("Microsoft.NET.Sdk", "src\\Shop\\Shop.csproj"),
            "tests/OtherTests.csproj": TESTS.format("Microsoft.NET.Sdk", "Other.csproj"),
        }
    )
    assert find_tests(shop, "src/Shop/Shop.csproj") == ["All.sln"]
    (shop / "All.sln").unlink()
    assert find_tests(shop, "src/Shop/Shop.csproj") == ["tests/ShopTests.csproj"]


def test_tests_that_cannot_be_restored_do_not_stop_the_site():
    assert restore("My Shop.csproj", []) == "dotnet restore 'My Shop.csproj'"
    assert restore("a.csproj", ["b.sln"]).endswith(" && (dotnet restore b.sln || true)")


def test_only_hosts_the_repo_already_names_are_opened(repo):
    config = (
        '<add key="mine" value="https://nuget.example.com/v3/index.json" /><add value="local" />'
    )
    libman = json.dumps({"defaultProvider": "cdnjs", "libraries": [{"provider": "unpkg"}]})
    shop = repo({"NuGet.Config": config, "Web/libman.json": libman, "web.config": config})
    assert sources(shop) == [
        "nuget.example.com:443",
        "api.cdnjs.com:443",
        "cdnjs.cloudflare.com:443",
        "unpkg.com:443",
    ]


@pytest.mark.parametrize(
    "text",
    [
        '{"sdk": {"version": "3.1.100"}, "msbuild-sdks": {"A": "1"}}',
        '{"msbuild-sdks": {"A": "1"}, "sdk": {"version": "3.1.100"}}',
    ],
)
def test_the_old_site_may_be_built_by_any_sdk(repo, text):
    (changed,) = without_sdk_pin(repo({"global.json": text})).values()
    assert json.loads(changed) == {"msbuild-sdks": {"A": "1"}}


def test_versions_are_named_the_way_people_say_them():
    names = [label(name) for name in ("netcoreapp3.1", "net5.0", "net10.0")]
    assert names == [".NET Core 3.1", ".NET 5", ".NET 10"]
