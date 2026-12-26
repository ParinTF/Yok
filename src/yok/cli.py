"""คำสั่ง yok ทั้งหมด"""

from __future__ import annotations

import argparse
import shutil
import sys
import time
import webbrowser
from collections.abc import Callable
from pathlib import Path

from rich.console import Console
from rich.text import Text

from . import demo, github, models, session, web
from .agents import Proof
from .sandbox import SandboxError
from .view import View

BEAST = 3
CRITIC_ROUNDS = 2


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
    if not demo.REPO.is_dir():
        raise session.JobError(f"ไม่พบ repo ตัวอย่างที่ {demo.REPO}")
    console.print(f"{demo.NOTE}\n")
    # ทำกับสำเนา ต่อให้สั่ง apply ไปแล้วก็เล่นเดโมใหม่ได้
    repo = args.out.resolve() / "demo-shop"
    shutil.copytree(demo.REPO, repo, dirs_exist_ok=True)
    (repo / "tests" / "test_ten_pieces.py").unlink(missing_ok=True)
    (repo / "tests" / "test_review_1_1.py").unlink(missing_ok=True)
    job = session.Job(
        repo=repo,
        bug=demo.BUG,
        protect=("tests",),
        racers=BEAST,
        critic_rounds=CRITIC_ROUNDS,
        out=args.out,
        note=demo.NOTE,
    )
    view = View(console, args.verbose)

    def approve(proof: Proof) -> str:
        view.show_proof(proof)
        console.print("\nเดโมตอบให้ว่าใช่")
        return ""

    return _run(job, demo.cast(), approve, view, args.web)


def _fix(args: argparse.Namespace, console: Console) -> int:
    repo = args.repo.resolve()
    if not repo.is_dir():
        raise session.JobError(f"ไม่พบโฟลเดอร์ {repo}")
    view = View(console, args.verbose)
    job = _job(args, repo, args.bug)
    return _run(job, _model_for(args), _approver(args, view), view, args.web)


def _run(
    job: session.Job,
    model_for: session.ModelFor,
    approve: session.Approve,
    view: View,
    show_web: bool,
) -> int:
    server = web.start(job.out) if show_web else None
    if server:
        view.console.print(Text(f"ดูสดที่ {server.url}", "dim"))
        webbrowser.open(server.url)
    result = session.run(job, model_for, approve, view)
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
    url = _handle_issue(args, view, repo, number, _approver(args, view))
    return 0 if url else 1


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
                _handle_issue(args, View(console, args.verbose), args.repo, number, lambda _: "")
            except (session.JobError, SandboxError, models.ModelError, github.GitHubError) as error:
                console.print(Text(f"{key}: {error}", "red"))
        if args.once:
            return 0
        time.sleep(args.every)


def _handle_issue(
    args: argparse.Namespace, view: View, repo: str, number: int, approve: session.Approve
) -> str:
    issue = github.read(repo, number)
    view.console.print(f"\n#{issue.number} {issue.title}")
    with github.checkout(repo) as folder:
        result = session.run(_job(args, folder, issue.text), _model_for(args), approve, view)
        view.finish(result)
        if not result.winner:
            return ""
        url = github.open_pull_request(folder, issue, result.folder)
    view.console.print(Text(f"เปิด PR แล้ว {url}", "bold green"))
    return url


def _job(args: argparse.Namespace, repo: Path, bug: str) -> session.Job:
    protect = args.protect
    if protect is None:
        protect = [name for name in ("tests", "test") if (repo / name).is_dir()]
    return session.Job(
        repo=repo,
        bug=bug,
        test=args.test,
        protect=tuple(protect),
        racers=args.racers or (BEAST if args.beast else 1),
        critic_rounds=CRITIC_ROUNDS if args.critic or args.beast else 0,
        image=args.image,
        setup=args.setup,
        network=args.network,
        max_steps=args.max_steps,
        token_budget=args.token_budget,
        out=args.out,
    )


def _model_for(args: argparse.Namespace) -> session.ModelFor:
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


def _approver(args: argparse.Namespace, view: View) -> Callable[[Proof], str]:
    def approve(proof: Proof) -> str:
        view.show_proof(proof)
        if args.yes:
            return ""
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
        prog="yok", description="บอกบั๊กเป็นภาษาคน แล้วให้ AI แก้จนพิสูจน์ได้ว่าหาย"
    )
    commands = parser.add_subparsers(required=True, metavar="คำสั่ง")

    out = argparse.ArgumentParser(add_help=False)
    out.add_argument("--out", type=Path, default=Path("runs"), help="โฟลเดอร์เก็บผลงาน")

    look = argparse.ArgumentParser(add_help=False)
    look.add_argument("-v", "--verbose", action="store_true", help="พิมพ์ทุกคำสั่งกับผลลัพธ์")

    work = argparse.ArgumentParser(add_help=False)
    work.add_argument("--test", default="", help="คำสั่งรันเทสต์ทั้งหมด ไม่ใส่ก็ได้ AI จะหาเอง")
    work.add_argument("--racers", type=int, default=0, help="ส่งกี่ตัวแข่งกันแก้")
    work.add_argument("--critic", action="store_true", help="ให้ AI อีกตัวคอยจับผิด")
    work.add_argument("--beast", action="store_true", help="เปิดทุกอย่าง: 3 ตัวแข่งกัน และมีตัวจับผิด")
    work.add_argument(
        "--model", action="append", help=f"ชื่อโมเดล ใส่ซ้ำได้หลายตัว ปกติคือ {models.DEFAULT_MODEL}"
    )
    work.add_argument("--base-url", help="ที่อยู่เซิร์ฟเวอร์แบบ OpenAI เช่น llama.cpp")
    work.add_argument(
        "--protect", nargs="*", metavar="PATH", help="ที่ที่ห้ามคนแก้แตะ ปกติคือ tests กับ test"
    )
    work.add_argument(
        "--setup", metavar="CMD", help='คำสั่งลงของที่ repo ต้องใช้ ปกติดูให้เอง ใส่ "" ถ้าไม่ต้องลง'
    )
    work.add_argument("--image", help="Docker image ที่ใช้ ต้องมี bash, git และ tar")
    work.add_argument("--network", action="store_true", help="ให้คอนเทนเนอร์ต่อเน็ตได้")
    work.add_argument("--max-steps", type=int, default=30, help="จำนวนรอบสูงสุดของแต่ละตัว")
    work.add_argument(
        "--token-budget",
        type=int,
        default=0,
        help=f"เพดาน token ของทั้งงาน ปกติคือ {session.TOKENS_PER_RACER:,} ต่อตัวที่แข่ง",
    )

    show = commands.add_parser("demo", parents=[out, look], help="ดูการทำงาน ไม่ต้องมี API key")
    show.add_argument("--web", action="store_true", help="เปิดหน้าเว็บดูสดไปด้วย")
    show.set_defaults(action=_demo)

    fix = commands.add_parser("fix", parents=[out, look, work], help="แก้บั๊กใน repo")
    fix.add_argument("repo", type=Path, help="โฟลเดอร์ของ repo")
    fix.add_argument("bug", nargs="?", default="", help="เล่าอาการ เช่น 'ซื้อครบ 10 ชิ้นแล้วไม่ลด'")
    fix.add_argument("--yes", action="store_true", help="ไม่ต้องถามก่อนใช้เทสต์ที่ AI เขียน")
    fix.add_argument("--web", action="store_true", help="เปิดหน้าเว็บดูสดไปด้วย")
    fix.set_defaults(action=_fix)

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

    issue = commands.add_parser(
        "issue", parents=[out, look, work], help="แก้ตาม GitHub issue แล้วเปิด PR"
    )
    issue.add_argument("issue", help="เช่น owner/repo#12 หรือลิงก์ของ issue")
    issue.add_argument("--yes", action="store_true", help="ไม่ต้องถามก่อนใช้เทสต์ที่ AI เขียน")
    issue.set_defaults(action=_issue)

    watch = commands.add_parser(
        "watch", parents=[out, look, work], help="เฝ้า repo แล้วแก้ issue ใหม่ให้เอง"
    )
    watch.add_argument("repo", help="เช่น owner/repo")
    watch.add_argument("--label", default="yok", help="รับเฉพาะ issue ที่ติดป้ายนี้")
    watch.add_argument("--every", type=int, default=60, help="เช็กทุกกี่วินาที")
    watch.add_argument("--once", action="store_true", help="เช็กรอบเดียวแล้วจบ")
    watch.set_defaults(action=_watch)
    return parser


if __name__ == "__main__":
    raise SystemExit(main())
