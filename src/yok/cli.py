"""คำสั่ง yok ทั้งหมด"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import sys
import time
import webbrowser
from collections.abc import Callable, Sequence
from contextlib import nullcontext
from dataclasses import replace
from functools import partial
from pathlib import Path
from typing import Any

from rich.console import Console
from rich.text import Text

from . import bugs, demo, demo_upgrade, exam, github, models, session, teams, upgrade, web
from .agents import ModelFor, Proof
from .report import objections
from .sandbox import SandboxError
from .sqlserver import TERMS
from .view import View

BEAST = 3
CRITIC_ROUNDS = 2
RIVALS = 2  # กี่ทีมที่ย้ายเว็บ .NET แข่งกัน
WHY = "error.txt"  # ทีมที่ทำต่อไม่ได้เขียนไว้ว่าเพราะอะไร
LIMIT, MOVE_LIMIT = "90m", "110m"  # ให้แต่ละทีมทำได้นานแค่ไหน การย้ายรุ่นต้องเปิดเว็บสองรุ่นด้วย
WAIT, MOVE_WAIT = "ปกติใช้เวลา 30 ถึง 60 นาที", "ปกติใช้เวลาราวหนึ่งชั่วโมง"  # บนเครื่องฟรีของ GitHub


def main(argv: list[str] | None = None) -> int:
    # จอ Windows บางเครื่องไม่ได้ใช้ UTF-8 ภาษาไทยจะพังตอนส่งผลลงไฟล์
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    console = Console()
    args = _parser().parse_args(argv)
    try:
        return args.action(args, console)
    except (session.JobError, SandboxError, models.ModelError, github.GitHubError) as error:
        console.print(Text(str(error), "red"))
        return 2
    except KeyboardInterrupt:
        console.print("หยุดแล้ว")
        return 130


def _demo(args: argparse.Namespace, console: Console) -> int:
    source = demo_upgrade.REPO if args.what == "upgrade" else demo.REPO
    if not source.is_dir():
        raise session.JobError(f"ไม่พบ repo ตัวอย่างที่ {source}")
    console.print(f"{demo.NOTE}\n")
    # ทำกับสำเนา ต่อให้สั่ง apply ไปแล้วก็เล่นเดโมใหม่ได้
    repo = args.out.resolve() / f"demo-{source.name}"
    shutil.rmtree(repo, ignore_errors=True)
    shutil.copytree(source, repo, ignore=shutil.ignore_patterns("bin", "obj", "__pycache__"))
    effort = {"racers": BEAST, "critic_rounds": CRITIC_ROUNDS, "note": demo.NOTE, "out": args.out}
    view = View(console, args.verbose)

    if args.what == "upgrade":
        move = upgrade.UpgradeJob(repo=repo, **effort)
        cast = demo.cast(demo_upgrade.SCRIPT)
        return _run(move, lambda: upgrade.run(move, cast, view), view, args.web)

    def approve(proof: Proof) -> str:
        view.show_proof(proof)
        console.print("\nเดโมตอบให้ว่าใช่")
        return ""

    job = bugs.BugJob(repo=repo, bug=demo.BUG, protect=("tests",), **effort)
    return _run(job, lambda: bugs.run(job, demo.cast(), approve, view), view, args.web)


def _fix(args: argparse.Namespace, console: Console) -> int:
    repo = args.repo.resolve()
    if not repo.is_dir():
        raise session.JobError(f"ไม่พบโฟลเดอร์ {repo}")
    view = View(console, args.verbose)
    job = _job(args, repo, args.bug)
    model_for, approve = _model_for(args), _approver(args, view)
    return _run(job, lambda: _solve(args, job, model_for, approve, view), view, args.web)


def _solve(
    args: argparse.Namespace,
    job: bugs.BugJob,
    model_for: ModelFor,
    approve: bugs.Approve,
    view: View,
) -> session.Result:
    if args.teams < 2:
        return bugs.run(job, model_for, approve, view)
    return teams.run(job, *_crowd(args), model_for, view)


def _crowd(args: argparse.Namespace) -> tuple[int, int]:
    """กี่ทีม และทำพร้อมกันกี่ทีม เซิร์ฟเวอร์ที่รันโมเดลเองมักตอบได้ทีละคน ถามพร้อมกันจะยิ่งช้า"""
    return args.teams, 1 if args.base_url else args.teams


def _upgrade(args: argparse.Namespace, console: Console) -> int:
    repo = args.repo.resolve()
    if not repo.is_dir():
        raise session.JobError(f"ไม่พบโฟลเดอร์ {repo}")
    view = View(console, args.verbose)
    job = upgrade.UpgradeJob(
        repo=repo,
        project=args.project,
        visits=tuple(args.visit),
        env=tuple(_pair(setting) for setting in args.env),
        allowed=tuple(f"{host}:443" for host in args.allow),
        setup=args.setup,
        databases=None if args.db == ["none"] else tuple(map(_seed, args.db)),
        accept_eula=args.accept_eula,
        **_effort(args),
    )
    model_for = _model_for(args)
    return _run(job, lambda: upgrade.run(job, model_for, view), view, args.web)


def _pair(setting: str) -> tuple[str, str]:
    name, equals, value = setting.partition("=")
    if not equals:
        raise session.JobError(f"เขียน --env แบบ ชื่อ=ค่า ที่ใส่มาคือ {setting}")
    return name, value


def _seed(option: str) -> tuple[str, Path]:
    """--db อ่านได้ทั้ง ไฟล์ และ ชื่อฐานข้อมูล=ไฟล์"""
    name, _, file = option.rpartition("=")
    return name, Path(file).resolve()


def _run(job: session.Job, work: Callable[[], session.Result], view: View, show_web: bool) -> int:
    server = web.start(job.out) if show_web else None
    if server:
        view.console.print(Text(f"ดูสดที่ {server.url}", "dim"))
        webbrowser.open(server.url)
    result = work()
    view.finish(result)
    if result.winner:
        view.console.print("อ่านที่แก้แล้วโอเค สั่ง yok apply เพื่อใส่ในไฟล์จริง")
    if server:
        view.console.print("หน้าเว็บยังเปิดอยู่ กด Ctrl+C เพื่อปิด")
        _wait()
    return 0 if result.winner else 1


def _apply(args: argparse.Namespace, console: Console) -> int:
    folder = args.run or session.latest(args.out)
    repo = session.apply(folder)
    console.print(Text(f"ใส่สิ่งที่แก้จาก {folder.name} ลงใน {repo} แล้ว", "green"))
    return 0


def _web(args: argparse.Namespace, console: Console) -> int:
    server = web.start(args.out, args.port)
    console.print(f"เปิดอยู่ที่ {server.url} กด Ctrl+C เพื่อปิด")
    webbrowser.open(server.url)
    _wait()
    return 0


def _exam(args: argparse.Namespace, console: Console) -> int:
    if args.read:
        print(exam.summary(exam.load(args.read)))
        return 0
    chosen = exam.tasks(args.task)
    model_for, effort = _model_for(args), _effort(args)
    marks = []
    for task in chosen:
        console.rule(task.name, align="left")
        listen = View(console, args.verbose)
        marks.append(exam.sit(task, model_for, listen=listen, crowd=_crowd(args), **effort))
        exam.save(marks, args.out / "exam.json")  # เก็บทุกข้อ หยุดกลางทางจะได้ไม่เสียของที่ทำไปแล้ว
    print(f"\n{exam.summary(marks)}")
    return 0


def _share(args: argparse.Namespace, console: Console) -> int:
    folder = args.run or session.latest(args.out, "trace.jsonl")
    target = args.to or Path(f"{folder.name}.html")
    target.write_text(web.single_file(folder), encoding="utf-8")
    console.print(Text(f"บันทึกเป็น {target} แล้ว เปิดดูได้โดยไม่ต้องมี yok", "green"))
    console.print("ในไฟล์มีโค้ดบางส่วนของ repo ด้วย เช็กก่อนส่งให้คนอื่น")
    return 0


def _issue(args: argparse.Namespace, console: Console) -> int:
    repo, number = github.parse(args.issue)
    view = View(console, args.verbose)
    if args.board:
        return _board(args, view, github.read(repo, number))
    if args.team:
        return _team(args, view, github.read(repo, number, args.progress))
    url = _handle_issue(args, view, repo, number, _approver(args, view))
    return 0 if url else 1


def _board(args: argparse.Namespace, view: View, issue: github.Issue) -> int:
    """เปิดข้อความบอกความคืบหน้า ถ้าขอของใหม่ก็ตกลงชื่อกันก่อน แล้วบอก workflow ว่าต้องเปิดกี่เครื่อง"""
    plan, names, number = "", [], ""
    # เว็บเดิมเป็นเฉลยอยู่แล้ว ไม่ต้องมีหลายทีมมาช่วยยืนยัน ทีมที่สองมีไว้เผื่อทีมแรกไปไม่รอด
    count = 0 if issue.idle else min(args.board, RIVALS) if issue.move else args.board
    teams = [*range(1, count + 1)]
    if teams:
        try:
            if issue.move:
                with github.checkout(issue) as folder:
                    upgrade.check(_move(args, issue, folder))
            elif issue.new and len(teams) > 1:
                with github.checkout(issue) as folder:
                    job = _job(args, issue.place(folder), issue.text)
                    plan, names = bugs.plan(job, _model_for(args)("planner"), view)
        except Exception as error:
            github.comment(issue, f"ยังไม่ได้เริ่ม\n\n```\n{error}\n```", "tried")
            raise
        # โมเดลเปิดบน CPU ช้าพอที่คนควรรู้ว่าปิดหน้านี้ไปทำอย่างอื่นก่อนได้
        wait = (MOVE_WAIT if issue.move else WAIT) if args.base_url else ""
        number = github.open_board(issue, count, plan, names, wait)
    with Path(os.environ.get("GITHUB_OUTPUT", os.devnull)).open("a", encoding="utf-8") as output:
        output.write(
            f"teams={teams}\nboard={number}\nlimit={MOVE_LIMIT if issue.move else LIMIT}\n"
        )
    return 0


def _team(args: argparse.Namespace, view: View, issue: github.Issue) -> int:
    """ทำ issue นี้ในฐานะทีมเดียว เก็บงานไว้ให้อีกเครื่องเอาไปสอบไขว้"""
    board, names = None, []
    if args.progress:
        # ย้ายรุ่นไม่ต้องสอบไขว้ ทีมแรกที่เสร็จก็พอแล้ว
        enough, checked = (1, 1) if issue.move and args.enough else (args.enough, args.checked)
        board = github.Board(issue.repo, args.progress, args.team, enough, checked)
        names = github.agreed(issue, args.progress)

    def listen(event: dict[str, Any]) -> None:
        view(event)
        if board:
            board(event)

    with github.checkout(issue) as folder:
        job: session.Job
        if issue.move:
            job = replace(_move(args, issue, folder), number=args.team)
            work = partial(upgrade.run, job, _model_for(args), listen)
        else:
            job = _job(args, issue.place(folder), bugs.agree(issue.text, names))
            job = replace(job, number=args.team, new=issue.new)
            work = partial(bugs.run, job, _model_for(args), bugs.unasked, listen)
        try:
            with board.waiting() if board else nullcontext():
                view.finish(work())
        except github.Enough as reason:
            view.console.print(str(reason))
        except Exception as error:
            args.out.mkdir(parents=True, exist_ok=True)
            (args.out / WHY).write_text(str(error), encoding="utf-8")
            raise
    return 0


def _watch(args: argparse.Namespace, console: Console) -> int:
    console.print(f"เฝ้า {args.repo} อยู่ จะรับเฉพาะ issue ที่ติดป้าย {args.label}")
    seen = github.Seen(args.out / "issues.json")
    while True:
        for number in github.waiting(args.repo, args.label):
            key = f"{args.repo}#{number}"
            if key in seen:
                continue
            seen.add(key)  # จดก่อนทำ ถ้าล้มจะได้ไม่วนทำอันเดิมไม่รู้จบ
            try:
                _handle_issue(args, View(console, args.verbose), args.repo, number, bugs.unasked)
            except (session.JobError, SandboxError, models.ModelError, github.GitHubError) as error:
                console.print(Text(f"{key}: {error}", "red"))
        if args.once:
            return 0
        time.sleep(args.every)


def _handle_issue(
    args: argparse.Namespace, view: View, repo: str, number: int, approve: bugs.Approve
) -> str:
    issue = github.read(repo, number, args.progress)
    view.console.print(f"\n#{issue.number} {issue.title}")

    def tell(text: str, mark: str = "tried") -> None:
        if args.comment:
            github.comment(issue, text, mark)

    if not args.judge:
        tell("รับเรื่องแล้ว กำลังทำอยู่", "took")
    stuck: Sequence[str] = ()
    doubt = ""
    try:
        with github.checkout(issue) as folder:
            if issue.move and args.judge:
                done = [*_folders(args.judge).values()]
                place, stuck = upgrade.best(done), upgrade.stuck(done)
            else:
                result = _do(args, issue, folder, approve, view)
                view.finish(result)
                place = result.folder if result.winner else None
                stuck = objections(result)
                doubt = " แต่ยังไม่มั่นใจ" if result.cross and not result.cross.sure else ""
            url = github.open_pull_request(folder, issue, place) if place else ""
    except KeyboardInterrupt:
        tell("หยุดก่อนจะทำเสร็จ")
        raise
    except Exception as error:
        tell(f"ทำไม่สำเร็จ\n\n```\n{error}\n```")
        raise
    if not place:
        more = "เล่าเพิ่มในนี้ได้เลยว่าต้องเป็นยังไง แล้วจะลองใหม่ให้"
        tell("\n\n".join(["ลองแล้วแต่ยังแก้ไม่ได้", *stuck, more]))
        return ""
    more = "ถ้ายังไม่ใช่หรืออยากได้อะไรเพิ่ม ตอบในนี้ได้เลย"
    story = github.story(place)
    done = "ย้ายให้แล้ว" if issue.move else "ทำให้แล้ว" if issue.new else "แก้แล้ว"
    tell(f"{done}{doubt} [อ่านแล้วกดรับได้ที่นี่]({url})\n\n{story}\n\n{more}", "did")
    view.console.print(Text(f"เปิดดูได้ที่ {url}", "bold green"))
    return url


def _do(
    args: argparse.Namespace, issue: github.Issue, folder: Path, approve: bugs.Approve, view: View
) -> session.Result:
    """ทำตาม issue ในเครื่องนี้ หรือสอบไขว้งานที่หลายเครื่องทำไว้แล้ว"""
    if issue.move:
        return upgrade.run(_move(args, issue, folder), _model_for(args), view)
    job = replace(_job(args, issue.place(folder), issue.text), new=issue.new)
    if args.judge:
        return teams.judge(job, _folders(args.judge), view)
    return _solve(args, job, _model_for(args), approve, view)


def _folders(place: Path) -> dict[int, Path]:
    """งานของแต่ละทีมที่โหลดมาไว้ใน place ชื่อโฟลเดอร์มีเลขของทีม เช่น team-2"""
    found = {}
    for trace in sorted(place.rglob("trace.jsonl")):
        # ถ้าเสร็จทีมเดียว GitHub จะวางของไว้ใน place เลย ไม่มีโฟลเดอร์ของทีม
        number = re.search(r"team-(\d+)$", trace.relative_to(place).parts[0])
        found[int(number[1]) if number else 1] = trace.parent
    if not found:  # ล้มตั้งแต่ก่อนเริ่ม เช่น ลงของที่ repo ต้องใช้ไม่ได้ คนที่รออยู่ต้องได้รู้ว่าเพราะอะไร
        reasons = dict.fromkeys(why.read_text("utf-8") for why in sorted(place.rglob(WHY)))
        raise session.JobError("\n\n".join(reasons) or f"ไม่มีงานของทีมไหนอยู่ใน {place}")
    return dict(sorted(found.items()))


def _job(args: argparse.Namespace, repo: Path, bug: str) -> bugs.BugJob:
    protect = args.protect
    if protect is None:
        protect = [name for name in ("tests", "test") if (repo / name).is_dir()]
    return bugs.BugJob(
        repo=repo,
        bug=bug,
        new=getattr(args, "new", False),
        test=args.test,
        protect=tuple(protect),
        image=args.image,
        setup=args.setup,
        network=args.network,
        **_effort(args),
    )


def _move(args: argparse.Namespace, issue: github.Issue, folder: Path) -> upgrade.UpgradeJob:
    """งานย้ายรุ่นตามที่ issue ขอ ถ้าใน repo มีไฟล์ข้อมูลอยู่ไฟล์เดียว ใช้เป็นข้อมูลเริ่มต้นของฐานข้อมูล"""
    repo = issue.place(folder)
    seeds = [file for kind in ("*.sql", "*.bak") for file in repo.glob(kind)]
    return upgrade.UpgradeJob(
        repo=repo,
        visits=issue.visits,
        databases=(("", seeds[0]),) if len(seeds) == 1 else (),
        accept_eula=issue.terms,
        setup=args.setup,
        **_effort(args),
    )


def _effort(args: argparse.Namespace) -> dict[str, Any]:
    """ตัวเลือกที่ทุกงานมีเหมือนกัน"""
    # ทีมหนึ่งมีตัวจับผิดอยู่แล้วเสมอ รอบเดียวพอ เพราะเดี๋ยวเทสต์ของทีมอื่นมาช่วยดูอีก
    in_teams = getattr(args, "teams", 1) > 1 or getattr(args, "team", None)
    rounds = CRITIC_ROUNDS if args.critic or args.beast else 0
    return {
        "racers": args.racers or (BEAST if args.beast else 1),
        "critic_rounds": 1 if in_teams else rounds,
        "review_tokens": args.review_tokens,
        "max_steps": args.max_steps,
        "token_budget": args.token_budget,
        "out": args.out,
    }


def _model_for(args: argparse.Namespace) -> ModelFor:
    """แจกโมเดลตามลำดับ ถ้าใส่หลายตัว ตัวจับผิดจะได้คนละโมเดลกับคนแก้ที่มันตรวจ"""
    names = args.model or [models.DEFAULT_MODEL]
    models.load(names[0], args.base_url)  # ถ้ายังไม่ได้ตั้งคีย์ จะได้รู้ก่อนเปิดคอนเทนเนอร์

    def pick(actor: str) -> models.Model:
        role, _, number = actor.partition("-")
        place = int(number or 1) - (1 if role == "fixer" else 0)
        return models.load(
            names[place % len(names)] if role != "tester" else names[0], args.base_url
        )

    return pick


def _approver(args: argparse.Namespace, view: View) -> bugs.Approve:
    def approve(proof: Proof) -> str | None:
        view.show_proof(proof)
        if args.yes:
            return None
        view.console.print("\nเทสต์นี้ตรงกับบั๊กที่หมายถึงไหม")
        view.console.print("กด Enter ถ้าใช่  พิมพ์บอกถ้าอยากให้แก้  หรือพิมพ์ q เพื่อเลิก", style="dim")
        try:
            answer = input("> ").strip()
        except EOFError:
            raise session.JobError("ไม่มีคนกดยืนยัน ใส่ --yes ถ้าจะให้ผ่านไปเลย") from None
        if answer.lower() == "q":
            raise session.JobError("เลิกแล้ว ไม่ได้แก้อะไร")
        return "" if answer.lower() in ("y", "yes", "ใช่") else answer

    return approve


def _wait() -> None:
    """ค้างไว้ให้หน้าเว็บยังเปิดดูได้ จนกว่าจะกด Ctrl+C"""
    try:
        while True:
            time.sleep(0.5)
    except KeyboardInterrupt:
        pass


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="yok", description="ให้ AI แก้บั๊ก เพิ่มของใหม่ หรืออัปเกรด .NET โดยพิสูจน์ได้ว่าถูก"
    )
    commands = parser.add_subparsers(required=True, metavar="คำสั่ง")

    out = argparse.ArgumentParser(add_help=False)
    out.add_argument("--out", type=Path, default=Path("runs"), help="โฟลเดอร์เก็บผลงาน")

    look = argparse.ArgumentParser(add_help=False)
    look.add_argument("-v", "--verbose", action="store_true", help="พิมพ์ทุกคำสั่งกับผลลัพธ์")

    team = argparse.ArgumentParser(add_help=False)
    team.add_argument("--racers", type=int, default=0, help="ส่งกี่ตัวแข่งกันแก้")
    team.add_argument("--critic", action="store_true", help="ให้ AI อีกตัวคอยจับผิด")
    team.add_argument("--beast", action="store_true", help="เปิดทุกอย่าง: 3 ตัวแข่งกัน และมีตัวจับผิด")
    team.add_argument(
        "--model", action="append", help=f"ชื่อโมเดล ใส่ซ้ำได้หลายตัว ปกติคือ {models.DEFAULT_MODEL}"
    )
    team.add_argument("--base-url", help="ที่อยู่เซิร์ฟเวอร์แบบ OpenAI เช่น llama.cpp")
    team.add_argument(
        "--setup", metavar="CMD", help='คำสั่งลงของที่ repo ต้องใช้ ปกติดูให้เอง ใส่ "" ถ้าไม่ต้องลง'
    )
    team.add_argument("--max-steps", type=int, default=30, help="จำนวนรอบสูงสุดของแต่ละตัว")
    team.add_argument(
        "--review-tokens",
        type=int,
        default=0,
        metavar="N",
        help="ให้ตัวจับผิดเขียนได้กี่ token ต่อรอบ ใช้ตอนโมเดลรันบน CPU ซึ่งเขียนช้า ปกติไม่จำกัด",
    )
    team.add_argument(
        "--token-budget",
        type=int,
        default=0,
        help=f"เพดาน token ของทั้งงาน ปกติคือ {session.TOKENS_PER_RACER:,} ต่อตัวที่แข่ง",
    )

    crowd = argparse.ArgumentParser(add_help=False)
    crowd.add_argument(
        "--teams",
        type=int,
        default=1,
        help="ให้กี่ทีมทำงานเดียวกันโดยไม่เห็นกัน แล้วเอาเทสต์ของทุกทีมมาสอบไขว้ ทุกทีมมีตัวจับผิดของตัวเอง",
    )

    work = argparse.ArgumentParser(add_help=False, parents=[team, crowd])
    work.add_argument("--test", default="", help="คำสั่งรันเทสต์ทั้งหมด ไม่ใส่ก็ได้ AI จะหาเอง")
    work.add_argument(
        "--protect",
        nargs="*",
        metavar="PATH",
        help="ที่ที่ห้ามคนแก้แตะ นอกจากเทสต์ที่มีอยู่แล้ว ปกติคือ tests กับ test",
    )
    work.add_argument("--image", help="Docker image ที่ใช้ ต้องมี bash, git และ tar")
    work.add_argument("--network", action="store_true", help="ให้คอนเทนเนอร์ต่อเน็ตได้")

    show = commands.add_parser("demo", parents=[out, look], help="ดูการทำงาน ไม่ต้องมี API key")
    show.add_argument(
        "what",
        nargs="?",
        choices=["bug", "upgrade"],
        default="bug",
        help="bug คือแก้บั๊ก upgrade คือย้ายเว็บ .NET Core 3.1 เป็น .NET 10",
    )
    show.add_argument("--web", action="store_true", help="เปิดหน้าเว็บดูสดไปด้วย")
    show.set_defaults(action=_demo)

    fix = commands.add_parser("fix", parents=[out, look, work], help="แก้บั๊กใน repo")
    fix.add_argument("repo", type=Path, help="โฟลเดอร์ของ repo")
    fix.add_argument("bug", nargs="?", default="", help="เล่าอาการ เช่น 'ซื้อครบ 10 ชิ้นแล้วไม่ลด'")
    fix.add_argument("--yes", action="store_true", help="ไม่ต้องถามก่อนใช้เทสต์ที่ AI เขียน")
    fix.add_argument("--web", action="store_true", help="เปิดหน้าเว็บดูสดไปด้วย")
    fix.set_defaults(action=_fix)

    add = commands.add_parser("add", parents=[out, look, work], help="เพิ่มของใหม่ใน repo")
    add.add_argument("repo", type=Path, help="โฟลเดอร์ของ repo")
    add.add_argument("bug", metavar="wish", help="เล่าว่าอยากได้อะไร เช่น 'คูปองลด 50 บาทเมื่อซื้อครบ 300'")
    add.add_argument("--yes", action="store_true", help="ไม่ต้องถามก่อนใช้เทสต์ที่ AI เขียน")
    add.add_argument("--web", action="store_true", help="เปิดหน้าเว็บดูสดไปด้วย")
    add.set_defaults(action=_fix, new=True)

    lift = commands.add_parser(
        "upgrade",
        parents=[out, look, team],
        help="ย้ายเว็บ .NET รุ่นเก่าเป็น .NET 10 โดยทุกหน้าต้องเหมือนเดิม",
    )
    lift.add_argument("repo", type=Path, help="โฟลเดอร์ของ repo")
    lift.add_argument("--project", default="", help="ไฟล์ .csproj ของเว็บ ใส่เมื่อมีหลายเว็บ")
    lift.add_argument(
        "--visit",
        action="append",
        default=[],
        metavar="REQUEST",
        help="คำขอที่อยากให้เทียบเพิ่ม เช่น /api/orders/1 หรือ 'FORM /login User=a&Password=b' ใส่ซ้ำได้",
    )
    lift.add_argument(
        "--env",
        action="append",
        default=[],
        metavar="NAME=VALUE",
        help="ค่าที่ต้องตั้งตอนเปิดเว็บ AI อ่านได้ อย่าใส่รหัสจริง",
    )
    lift.add_argument(
        "--allow",
        action="append",
        default=[],
        metavar="HOST",
        help="ที่โหลด package อื่นนอกจาก NuGet ที่ AI ต้องไปถึง",
    )
    lift.add_argument(
        "--db",
        action="append",
        default=[],
        metavar="[NAME=]FILE",
        help="ข้อมูลเริ่มต้นของ SQL Server เป็น .sql หรือ .bak ใส่ none ถ้าเว็บเปิดได้โดยไม่ต้องใช้",
    )
    lift.add_argument(
        "--accept-eula",
        action="store_true",
        help=f"ยอมรับเงื่อนไขของ SQL Server Developer ({TERMS})",
    )
    lift.add_argument("--web", action="store_true", help="เปิดหน้าเว็บดูสดไปด้วย")
    lift.set_defaults(action=_upgrade)

    use = commands.add_parser("apply", parents=[out], help="เอาสิ่งที่แก้ไปใส่ใน repo จริง")
    use.add_argument("run", type=Path, nargs="?", help="โฟลเดอร์ผลงาน ไม่ใส่คืออันล่าสุด")
    use.set_defaults(action=_apply)

    page = commands.add_parser("web", parents=[out], help="เปิดหน้าเว็บดูงานทั้งหมด")
    page.add_argument("--port", type=int, default=web.PORT)
    page.set_defaults(action=_web)

    share = commands.add_parser("share", parents=[out], help="บันทึกงานหนึ่งเป็นไฟล์ HTML ไว้โชว์")
    share.add_argument("run", type=Path, nargs="?", help="โฟลเดอร์ผลงาน ไม่ใส่คืออันล่าสุด")
    share.add_argument("--to", type=Path, help="ชื่อไฟล์ที่จะบันทึก")
    share.set_defaults(action=_share)

    test = commands.add_parser(
        "exam",
        parents=[out, look, team, crowd],
        help="ให้ AI ทำโจทย์ที่มีเฉลย วัดว่าโมเดลไหนเก่งแค่ไหน",
    )
    test.add_argument("task", nargs="*", help="ชื่อข้อ ไม่ใส่คือทำทุกข้อ")
    test.add_argument(
        "--read", type=Path, nargs="+", metavar="FILE", help="รวมผลจากไฟล์ exam.json ที่เคยทำไว้"
    )
    test.set_defaults(action=_exam)

    issue = commands.add_parser(
        "issue", parents=[out, look, work], help="แก้ตาม GitHub issue แล้วเปิด PR"
    )
    issue.add_argument("issue", help="เช่น owner/repo#12 หรือลิงก์ของ issue")
    issue.add_argument("--yes", action="store_true", help="ไม่ต้องถามก่อนใช้เทสต์ที่ AI เขียน")
    issue.add_argument("--comment", action="store_true", help="ตอบความคืบหน้าไว้ใน issue ด้วย")
    # ขั้นย่อยที่ workflow ใช้แบ่งงานให้หลายเครื่อง
    issue.add_argument("--board", type=int, metavar="N", help="เปิดข้อความบอกความคืบหน้าของ N ทีม")
    issue.add_argument("--team", type=int, metavar="K", help="ทำในฐานะทีมที่ K แล้วเก็บงานไว้")
    issue.add_argument("--progress", metavar="ID", help="เลขของข้อความที่ใช้บอกความคืบหน้า")
    issue.add_argument(
        "--enough", type=int, default=0, metavar="N", help="หยุดเมื่อมีคำตอบแล้ว N ทีม ใช้กับ --team"
    )
    issue.add_argument(
        "--checked", type=int, default=1, metavar="N", help="แต่ต้องมีทีมอื่นตรวจเสร็จแล้ว N ทีมด้วย"
    )
    issue.add_argument("--judge", type=Path, metavar="DIR", help="สอบไขว้งานของทุกทีมใน DIR แล้วส่ง")
    issue.set_defaults(action=_issue)

    watch = commands.add_parser(
        "watch", parents=[out, look, work], help="เฝ้า repo แล้วแก้ issue ใหม่ให้เอง"
    )
    watch.add_argument("repo", help="เช่น owner/repo")
    watch.add_argument("--label", default="yok", help="รับเฉพาะ issue ที่ติดป้ายนี้")
    watch.add_argument("--every", type=int, default=60, help="เช็กทุกกี่วินาที")
    watch.add_argument("--once", action="store_true", help="เช็กรอบเดียวแล้วจบ")
    watch.add_argument("--comment", action="store_true", help="ตอบความคืบหน้าไว้ใน issue ด้วย")
    watch.set_defaults(action=_watch, judge=None, progress=None)
    return parser


if __name__ == "__main__":
    raise SystemExit(main())
