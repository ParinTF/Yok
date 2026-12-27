"""กติกาของงานอัปเกรด รันเว็บจริงใน Docker แต่ใช้คำตอบที่เขียนเตรียมไว้

SDK รุ่นเก่าต้องโหลดเพิ่มอีกตัว ที่นี่เลยใช้รุ่นเดียวเป็นทั้งรุ่นเก่าและรุ่นใหม่
ส่วนการย้ายจาก .NET Core 3.1 จริงๆ คือเทสต์ของเดโมที่อยู่ท้ายไฟล์
"""

import json
import os
import shutil
from pathlib import Path

import pytest

from yok import demo, demo_upgrade, dotnet, upgrade
from yok.cli import main
from yok.loop import Check
from yok.models import Scripted
from yok.session import JobError, apply, latest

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
    }


def test_a_site_that_did_not_change_passes(goal):
    # หน้าแรกมีทั้งเวลาและรหัสสุ่ม ถ้าเทียบตรงๆ จะไม่มีวันเหมือน
    finding = goal.check(b"", [], [])
    assert finding.ok, finding.output


def test_a_page_that_reads_differently_is_found_and_may_be_argued(goal, edit):
    patch = edit("s/d\\/M\\/yyyy/yyyy-MM-dd/")
    finding = goal.check(patch, [], [])
    assert not finding.ok and finding.debatable
    assert [case.command for case in finding.failed] == ["GET /"]
    assert finding.output.startswith("6 of 7 requests get the same answer as on net10.0.")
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
    assert goal.check(patch, [case], []).failed == (case,)
    assert goal.check(patch, [case], [case]).ok
    assert goal.check(b"", [case], []).ok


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
    assert "ได้คำตอบเหมือนกัน 6 รายการ อีก 1 รายการรอคนตัดสิน" in report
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
    code.write_text(text.replace('app.MapGet("/",', 'app.MapGet("/home",'), encoding="utf-8")
    job = upgrade.UpgradeJob(repo=repo, setup="", out=tmp_path / "runs")
    with pytest.raises(JobError, match=r"(?s)GET /: 404.*--visit"), upgrade.opened(job, quiet):
        pass
    with (
        pytest.raises(JobError, match="Write it like GET"),
        upgrade.opened(upgrade.UpgradeJob(repo=repo, visits=("home",)), quiet),
    ):
        pass


@pytest.mark.skipif(
    not os.environ.get("YOK_ONLINE"), reason="ต้องโหลด SDK รุ่นเก่ากับ package เปิดด้วย YOK_ONLINE=1"
)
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
