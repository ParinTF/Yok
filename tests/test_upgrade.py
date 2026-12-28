"""กติกาของงานอัปเกรด รันเว็บจริงใน Docker แต่ใช้คำตอบที่เขียนเตรียมไว้

SDK รุ่นเก่าต้องโหลดเพิ่มอีกตัว ที่นี่เลยใช้รุ่นเดียวเป็นทั้งรุ่นเก่าและรุ่นใหม่
ส่วนการย้ายจาก .NET Core 3.1 จริงๆ คือเทสต์ของเดโมที่อยู่ท้ายไฟล์
"""

import json
import os
import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from yok import demo, demo_upgrade, dotnet, prompts, upgrade
from yok.cli import main
from yok.loop import Check
from yok.models import Scripted
from yok.pages.databases import FILES
from yok.sandbox import docker
from yok.session import JobError, apply, latest
from yok.sqlserver import TERMS, SqlServer

ONLINE = pytest.mark.skipif(
    not os.environ.get("YOK_ONLINE"),
    reason="ต้องโหลด SDK รุ่นเก่า package และ SQL Server เปิดด้วย YOK_ONLINE=1",
)

TINY = Path(__file__).parent / "tiny-site"


def quiet(event):
    pass


@pytest.fixture(scope="module", autouse=True)
def one_sdk():
    with pytest.MonkeyPatch.context() as patch:
        patch.setitem(dotnet.OLD, "net10.0", "")
        yield


@pytest.fixture(scope="module")
def tiny(image, tmp_path_factory):
    return shutil.copytree(TINY, tmp_path_factory.mktemp("sites") / "tiny")


@pytest.fixture(scope="module")
def goal(tiny, tmp_path_factory):
    """เว็บเล็กๆ ที่จดคำตอบไว้แล้ว"""
    job = upgrade.UpgradeJob(repo=tiny, out=tmp_path_factory.mktemp("runs"), setup="")
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("TZ", "Asia/Bangkok")
        with upgrade.opened(job, quiet) as (goal, _):
            yield goal


@pytest.fixture
def edit(goal):
    """แก้เว็บด้วยคำสั่ง sed แล้วคืน patch"""

    def edit(change):
        with goal.lab.box() as box:
            box.run(f"sed -i '{change}' Program.cs")
            return box.diff()

    return edit


def test_every_page_and_form_of_the_old_site_is_recorded(goal):
    asked = {page["request"]: page["status"] for page in goal._pages}
    assert asked == {
        "GET /": 200,
        "GET /list": 200,
        "GET /gone": 404,
        "GET /items/0": 200,
        "FORM /list": 200,
        "FORM /list name=ทดสอบ&note=ทดสอบ": 200,
        "GET /items/1": 200,
        "GET /api/names": 200,  # ไม่มีลิงก์ไปถึง แต่อ่านที่อยู่จากโค้ดได้
    }


def test_the_site_runs_in_the_time_zone_of_this_machine(goal):
    # เวลาไทยกับ UTC ต้องไม่ใช่เลขเดียวกัน ไม่งั้นหน้าที่สลับสองอย่างนี้จะดูเหมือนเดิม
    assert "<p>เร็วกว่า UTC 07:00:00</p>" in goal._pages[0]["body"]


def test_a_machine_without_a_zone_name_counts_the_hours(monkeypatch):
    class Thai(datetime):
        def astimezone(self, tz=None):
            return super().astimezone(tz or timezone(timedelta(hours=7)))

    monkeypatch.delenv("TZ", raising=False)
    monkeypatch.setattr(upgrade.Path, "is_symlink", lambda _: False)  # เหมือนบน Windows
    monkeypatch.setattr(upgrade, "datetime", Thai)
    assert upgrade.time_zone() == "Etc/GMT-7"  # ชื่อแบบนี้กลับเครื่องหมายกับที่คนใช้กัน


def test_agents_can_look_up_what_is_known_to_change(goal):
    with goal.lab.box() as box:
        assert "FormInputRenderMode" in box.run(f"grep -i -A6 buddhist {prompts.NOTES}").output
    system, _ = goal.assignment(1, False)
    assert prompts.NOTES in system and "10.0.x" in system


def test_a_site_that_did_not_change_passes(goal):
    # หน้าแรกมีทั้งเวลาและรหัสสุ่ม ถ้าเทียบตรงๆ จะไม่มีวันเหมือน
    finding = goal.check(b"", [], [])
    assert finding.ok, finding.output


def test_a_page_that_reads_differently_is_found_and_may_be_argued(goal, edit):
    patch = edit("s/d\\/M\\/yyyy/yyyy-MM-dd/")
    finding = goal.check(patch, [], [])
    assert not finding.ok and finding.debatable
    assert [case.command for case in finding.failed] == ["GET /"]
    assert finding.output.startswith("7 of 8 requests get the same answer as on net10.0.")
    assert goal.check(patch, [], finding.failed).ok
    # หน้าที่เคยเถียงแล้ว ถ้าต่างไปจากเดิมอีกต้องกลับมาฟ้อง
    assert not goal.check(edit("s/d\\/M\\/yyyy/yyyy/"), [], finding.failed).ok


def test_a_page_that_crashes_cannot_be_argued_away(goal, edit):
    finding = goal.check(edit("s/{names\\[i\\]}/{names[i + 9]}/"), [], [])
    assert not finding.ok and not finding.debatable
    assert "GET /items/0\nGET /items/1\n+500\nSystem.ArgumentOutOfRangeException" in finding.output


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ("s/names.Count/names.Size/", "error CS1061"),
        ('1a throw new Exception("เปิดไม่ขึ้น");', "stopped while starting:\nUnhandled exception."),
    ],
)
def test_a_site_that_does_not_run_says_why(goal, edit, change, reason):
    finding = goal.check(edit(change), [], [])
    assert not finding.ok and not finding.failed and reason in finding.output


def test_the_critic_has_to_show_a_request_that_differs(goal, edit):
    patch = edit("s/FromDays(2)/FromDays(3)/")
    assert goal.check(patch, [], []).ok  # ไม่มีหน้าไหนลิงก์ไป เดินดูเองไม่มีทางเจอ

    def told(text):
        return goal.read_case(text, None, "", patch)

    for text, reason in {
        "TRY: none": "not compared anything yet",
        "เจอแล้ว": "TRY: <request>",
        "TRY: เปิดดูเอง": "Cannot read this request",
        "TRY: GET /list": "Both versions give the same answers",
    }.items():
        answer = told(text)
        assert isinstance(answer, Check) and not answer.ok and reason in answer.output
    assert told("TRY: none") is None

    case = told("WHY: จอหน้าร้านอ่าน open\nTRY: GET /list\nTRY: GET /api/count")
    assert (case.note, case.command) == ("จอหน้าร้านอ่าน open", "GET /list\nGET /api/count")
    assert '-"open": "2.00:00:00"' in case.output and '+"open": "3.00:00:00"' in case.output
    assert told("เวลาเปิดร้านเปลี่ยน\nTRY: GET /api/count\nTASK_DONE").note == "เวลาเปิดร้านเปลี่ยน"
    assert goal.check(patch, [case], []).failed == (case,)
    assert goal.check(patch, [case], [case]).ok
    assert goal.check(b"", [case], []).ok


def test_the_critic_hears_what_the_old_version_answers(goal, edit):
    patch = edit("s/FromDays(2)/FromDays(3)/")

    def heard(script):
        return goal.beside(script, "review_1_1", patch)

    assert heard("cat Program.cs; pages; pages --build") == ""
    assert heard("pages 'เปิดดูเอง'") == "" and heard('pages "GET $path"') == ""
    assert (
        heard("pages 'GET /list' \"GET /items/0\" | head")
        == "The old version gives the same answer."
    )
    told = heard("cd /work && pages 'GET /api/count'")
    assert "differently" in told and '-"open": "2.00:00:00"' in told
    # ลองเทียบไปแล้วจริง จึงบอกได้ว่าไม่เจออะไร
    assert goal.read_case("TRY: none", None, "review_1_1", patch) is None


def test_a_whole_job_from_the_first_edit_to_the_real_files(tiny, tmp_path):
    def bash(text):
        return f"แก้\n```bash\n{text}\npages\n```"

    script = {
        "fixer-1": [
            bash("sed -i 's/>รายการ</>ทั้งหมด</; s/FromDays(2)/FromDays(3)/' Program.cs"),
            "เสร็จแล้ว\nTASK_DONE",  # ยังไม่เสร็จ และไม่ได้เถียงด้วย
            "เสร็จแล้ว\nDISPUTE: เจ้าของขอเปลี่ยนคำเอง\nTASK_DONE",
            bash("sed -i 's/FromDays(3)/FromDays(2)/' Program.cs"),
            "ตั้ง open กลับเป็นแบบเดิม\nTASK_DONE",
        ],
        "critic-1": [
            "WHY: จอหน้าร้านอ่าน open\nTRY: GET /api/count\nTASK_DONE",
            "TRY: GET /api/count?all=1\nTASK_DONE",
            "TRY: none\nTASK_DONE",
        ],
    }
    actors = {actor: Scripted(replies) for actor, replies in script.items()}
    repo = shutil.copytree(tiny, tmp_path / "tiny")
    job = upgrade.UpgradeJob(repo=repo, critic_rounds=2, setup="", out=tmp_path / "runs")
    events = []
    result = upgrade.run(job, actors.__getitem__, events.append)

    assert result.winner.solved and [case.note for case in result.kept] == ["จอหน้าร้านอ่าน open"]
    assert [dispute.proof.command for dispute in result.winner.disputes] == ["GET /"]
    report = (result.folder / "report.md").read_text(encoding="utf-8")
    assert "ได้คำตอบเหมือนกัน 7 รายการ อีก 1 รายการรอคนตัดสิน" in report
    assert "คนแก้บอกว่า: เจ้าของขอเปลี่ยนคำเอง" in report and '-<a href="/list">รายการ</a>' in report
    kinds = [event["event"] for event in events if event["actor"] in ("past", "job")]
    assert kinds == ["start", "visiting", "pages", "finish"]
    apply(result.folder)
    code = (repo / "Program.cs").read_text(encoding="utf-8")
    assert ">ทั้งหมด</a>" in code and "FromDays(2)" in code


def test_command_line_options_reach_the_job(tiny, monkeypatch, capsys):
    jobs = []

    def stop(job, model_for, listen):
        jobs.append(job)
        raise JobError("พอแค่นี้")

    monkeypatch.setattr(upgrade, "run", stop)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "x")
    command = ["upgrade", str(tiny), "--beast", "--project", "Tiny.csproj"]
    command += ["--visit", "/a", "--visit", "FORM /b x=1", "--env", "Key=a=b", "--allow", "x.y"]
    assert main(command) == 2 and main(["upgrade", str(tiny), "--env", "Key"]) == 2
    (job,) = jobs
    assert (job.racers, job.critic_rounds, job.project) == (3, 2, "Tiny.csproj")
    assert (job.visits, job.env) == (("/a", "FORM /b x=1"), (("Key", "a=b"),))
    assert job.allowed == ("x.y:443",)
    assert "เขียน --env แบบ ชื่อ=ค่า" in capsys.readouterr().out


def test_a_site_that_never_worked_is_not_a_guide(tiny, tmp_path):
    repo = shutil.copytree(tiny, tmp_path / "tiny")
    code = repo / "Program.cs"
    text = code.read_text(encoding="utf-8")
    closed = "app.Run(http => { http.Response.StatusCode = 503; return Task.CompletedTask; });"
    code.write_text(f"{text.removesuffix('app.Run();\n')}{closed}\napp.Run();\n", encoding="utf-8")
    job = upgrade.UpgradeJob(repo=repo, setup="", out=tmp_path / "runs")
    with pytest.raises(JobError, match=r"(?s)GET /: 503.*--visit"), upgrade.opened(job, quiet):
        pass
    with (
        pytest.raises(JobError, match="Write it like GET"),
        upgrade.opened(upgrade.UpgradeJob(repo=repo, visits=("home",)), quiet),
    ):
        pass


def test_sql_server_is_opened_only_after_someone_accepts_its_terms(tmp_path):
    desk = demo.EXAMPLES / "leave-desk"
    script = desk / "database.sql"

    def seeds(repo=desk, **given):
        job = upgrade.UpgradeJob(repo=repo, out=tmp_path, **given)
        return upgrade._seeds(job, next(repo.glob("*.csproj")).name)

    assert seeds(demo.EXAMPLES / "loan-desk") is None and seeds(databases=None) is None
    with pytest.raises(JobError, match=TERMS.partition("?")[0]):
        seeds()
    assert seeds(accept_eula=True) == {}
    for name in ("", "LeaveDb"):
        assert seeds(databases=((name, script),), accept_eula=True) == {"LeaveDb": script}
    with pytest.raises(JobError, match="เว็บนี้ใช้ LeaveDb"):
        seeds(databases=(("Payroll", script),), accept_eula=True)
    with pytest.raises(JobError, match="ไม่พบไฟล์"):
        seeds(databases=(("", desk / "nothing.bak"),), accept_eula=True)


@ONLINE
def test_a_backup_from_another_machine_can_be_the_first_data(image, tmp_path):
    backup = tmp_path / "shop.bak"
    with SqlServer(image) as there:
        there.wait()
        there.load("LeaveDb", demo.EXAMPLES / "leave-desk" / "database.sql")
        docker("cp", f"{there._id}:{FILES}/LeaveDb.yok.bak", str(backup))
    with SqlServer(image) as here:
        here.wait()
        here.load("Copy", backup)
        names = here._sqlcmd("-d", "Copy", "-f", "65001", "-Q", "SELECT Name FROM Employees")
    assert "กำพล ใจดี" in names


@ONLINE
def test_what_a_site_saves_has_to_stay_the_same_too(tmp_path):
    """เปิด SQL Server Developer จริง ซึ่งแปลว่าคนที่สั่งเทสต์นี้ยอมรับเงื่อนไขของมันแล้ว"""
    repo = shutil.copytree(demo.EXAMPLES / "leave-desk", tmp_path / "leave-desk")
    job = upgrade.UpgradeJob(
        repo=repo,
        databases=(("", repo / "database.sql"),),
        accept_eula=True,
        out=tmp_path / "runs",
    )
    version = "s/netcoreapp3.1/net10.0/; s/3.1.32/10.0.1/"
    trust = "s/ActiveResultSets=True/&;TrustServerCertificate=True/"
    mode = "Microsoft.AspNetCore.Mvc.Rendering.FormInputRenderMode.AlwaysUseCurrentCulture"
    option = f"AddViewOptions(o => o.HtmlHelperOptions.FormInputRenderMode = {mode})"
    dates = f"s/AddRazorPages()/&.{option}/"
    later = "s/LastDay = FirstDay/&.AddHours(9)/"  # หน้าเว็บขึ้นแค่วันที่ เลยไม่มีใครเห็น

    with upgrade.opened(job, quiet) as (goal, _):
        asked = [page["request"] for page in goal._pages]
        assert "FORM /New Reason=ทดสอบ" in asked and asked[-1] == "DATA dbo.Leaves"
        assert not any(None in (page["path"], page["body"]) for page in goal._pages)

        def check(*changes):
            files = {version: "LeaveDesk.csproj", trust: "appsettings.json", dates: "Startup.cs"}
            with goal.lab.box() as box:
                for change in changes:
                    file = files.get(change, "Pages/New.cshtml.cs")
                    assert not box.run(f"sed -i '{change}' {file}").exit_code
                return goal.check(box.diff(), [], [])

        refused = check(version)
        assert not refused.debatable and "Certificate failed chain validation" in refused.output
        shown = check(version, trust)
        assert [case.command for case in shown.failed] == ["GET /New"]
        assert 'value="2569-' in shown.output and shown.debatable
        saved = check(version, trust, dates, later)
        assert [case.command for case in saved.failed] == ["DATA dbo.Leaves"]
        assert "00:00:00.000" in saved.output and "09:00:00.000" in saved.output
        assert check(version, trust, dates).ok


@ONLINE
def test_demo_moves_a_real_3_1_site_and_the_smallest_change_loses(tmp_path, monkeypatch):
    cast = demo.cast
    monkeypatch.setattr(demo, "cast", lambda script: cast(script, pace=0))
    assert main(["demo", "upgrade", "--out", str(tmp_path)]) == 0
    folder = latest(tmp_path)
    summary = json.loads((folder / "summary.json").read_text(encoding="utf-8"))
    first, second, third = summary["racers"]
    assert summary["winner"] == "fixer-2" and all(racer["solved"] for racer in summary["racers"])
    assert (first["caught"], second["caught"], third["caught"]) == (1, 0, 0)
    assert third["lines"] < second["lines"] < first["lines"] and len(third["missed"]) == 1
    assert "length.days" in third["missed"][0]
    before = (demo_upgrade.REPO / "LoanDesk.csproj").read_text(encoding="utf-8")
    assert "netcoreapp3.1" in before  # ต้นฉบับยังเป็นรุ่นเก่า ไว้เล่นเดโมใหม่
