"""พิมพ์สิ่งที่เกิดขึ้นลงจอดำ หลายตัวทำพร้อมกันได้ แต่ละบรรทัดจึงบอกว่าใครพูด"""

from __future__ import annotations

from typing import Any

from rich.console import Console
from rich.padding import Padding
from rich.syntax import Syntax
from rich.table import Table
from rich.text import Text

from .agents import UNREADABLE, Proof, prose
from .loop import BLOCK
from .report import CAREFUL, REASONS, lasted, name, objections
from .session import Result

COLORS = ("magenta", "yellow", "cyan", "green", "blue")


class View:
    def __init__(self, console: Console, detail: bool = False) -> None:
        self.console = console
        self.detail = detail  # พิมพ์คำสั่งกับผลลัพธ์ของทุกรอบด้วย
        self._thoughts: dict[str, str] = {}
        self._racing = False
        self._new = False  # เพิ่มของใหม่ ไม่ใช่แก้บั๊ก
        self._team = ""  # ทีมที่กำลังพูด ถ้าทำหลายทีม

    def __call__(self, event: dict[str, Any]) -> None:
        handler = getattr(self, f"_on_{event['event']}", None)
        self._team = f"ทีม {event['team']} " if "team" in event else ""
        # หลายทีมพูดปนกัน หัวข้อใหญ่ของแต่ละทีมจึงบอกอะไรไม่ได้
        if handler and not (self._team and event["event"] == "begin"):
            handler(event)

    def _on_preparing(self, event: dict[str, Any]) -> None:
        self.console.print("ลงของที่ repo นี้ต้องใช้ก่อน ทำครั้งเดียว รอบหน้าใช้ของเดิม")
        self.console.print(Text(f"$ {event['setup']}", "dim"))

    def _on_start(self, event: dict[str, Any]) -> None:
        self._new = event["kind"] == "add"
        lead = {"bug": "อาการ", "upgrade": "งาน"}.get(event["kind"], "อยากได้")
        self.console.print(Text.assemble((f"{lead}  ", "dim"), (event["bug"], "bold")))

    def _on_teams(self, event: dict[str, Any]) -> None:
        self._title(f"เอาเทสต์ {len(event['tests'])} อันมาสอบ {len(event['able'])} คำตอบ")
        self._tests = event["tests"]
        self.console.print(Text("  ".join(f"ทีม {number}" for number in event["able"]), "dim"))

    def _on_row(self, event: dict[str, Any]) -> None:
        test = self._tests[event["test"]]
        line = Text()
        for ok in event["passed"]:
            mark, color = {True: ("ผ่าน", "green"), False: ("ตก ", "red"), None: ("-  ", "dim")}[ok]
            line.append(f"{mark}   ", color)
        whose = f"เทสต์ของทีม {test['team']}: " if test["team"] else ""
        line.append(whose + " ".join(test["note"].split()))
        self.console.print(line, no_wrap=not self.detail, overflow="ellipsis")

    def _on_void(self, event: dict[str, Any]) -> None:
        for place, reason in event["tests"].items():
            note = " ".join(self._tests[place]["note"].split())
            who = "คนแก้ในทีมนั้นบอกว่าเทสต์ผิด: " if self._tests[place]["team"] else ""
            self.console.print(Text(f"ไม่นับ: {note}\n  {who}{reason}", "dim"))

    def _on_visiting(self, event: dict[str, Any]) -> None:
        self._title(f"เปิดเว็บเดิมบน {event['version']} แล้วเดินดูทุกหน้า")

    def _on_pages(self, event: dict[str, Any]) -> None:
        pages = event["pages"]
        self.console.print(f"จดคำตอบไว้ {len(pages)} คำขอ รุ่นใหม่ต้องตอบให้เหมือน")
        for page in pages if self.detail else pages[:12]:
            tone = "dim" if page["status"] < 400 else "yellow"
            self.console.print(Text(f"  {page['status']}  {page['request']}", tone), soft_wrap=True)
        if len(pages) > 12 and not self.detail:
            self.console.print(Text(f"  ... อีก {len(pages) - 12} คำขอ", "dim"))
        for command in event["tests"]:
            self.console.print(Text(f"  เทสต์เดิมก็ต้องผ่านด้วย  {command}", "dim"))

    def _on_error(self, event: dict[str, Any]) -> None:
        if self._team:  # ทีมเดียวหยุด งานยังไปต่อ
            self._say(event["actor"], event["message"], ("หยุด", "red"))

    def _on_begin(self, event: dict[str, Any]) -> None:
        if event["actor"] == "planner":
            self._title("ตกลงกันก่อนว่าจะเรียกอะไรว่าอะไร")
        elif event["actor"] == "tester":
            self._title("เขียนเทสต์ที่บอกว่าเสร็จเมื่อไหร่" if self._new else "เขียนเทสต์ที่จับบั๊กนี้")
        elif event["actor"].startswith("fixer") and not self._racing:
            self._racing = True
            self._title("ลงมือทำ" if self._new else "ลงมือแก้")

    def _on_suite(self, event: dict[str, Any]) -> None:
        if not event["ok"]:
            self.console.print(
                Text(
                    f"\nระวัง: เทสต์เดิม ({event['command']}) ล้มอยู่ก่อนแล้ว "
                    "เลยใช้เช็กไม่ได้ว่าแก้แล้วมีส่วนอื่นพังไหม",
                    "yellow",
                )
            )

    def _on_reply(self, event: dict[str, Any]) -> None:
        self._thoughts[event["actor"]] = prose(BLOCK.sub("", event["text"]))

    def _on_command(self, event: dict[str, Any]) -> None:
        good = event["exit_code"] == 0
        status = (f"exit {event['exit_code']}", "green" if good else "yellow")
        self._say(event["actor"], self._thoughts.get(event["actor"], ""), status)
        if self.detail:
            code = Syntax(event["command"].strip(), "bash", background_color="default")
            self.console.print(Padding.indent(code, 4))
            self._quote(event["output"])

    def _on_bad_format(self, event: dict[str, Any]) -> None:
        self._say(event["actor"], "ตอบผิดรูปแบบ ขอให้ตอบใหม่", ("", ""))

    def _on_shortened(self, event: dict[str, Any]) -> None:
        self._say(event["actor"], "คุยกันยาวเกินที่โมเดลรับได้ เลยตัดผลของคำสั่งเก่าๆ ออก", ("", ""))

    def _on_passed(self, event: dict[str, Any]) -> None:
        self._say(event["actor"], "ผ่านการตรวจในสำเนาสะอาด ส่งต่อให้ตัวจับผิด", ("ผ่าน", "green"))

    def _on_look_back(self, event: dict[str, Any]) -> None:
        count, again = len(event["places"]), ("ดูอีกครั้ง", "yellow")
        self._thoughts[event["actor"]] = ""
        if event["actor"].startswith("tester"):
            self._say(event["actor"], f"ถามต่อว่ายังขาดเรื่องไหนใน {count} ข้อที่คอมเมนต์บอกไว้", again)
            return
        self._say(event["actor"], f"ถามกลับว่าที่อื่นต้องแก้ด้วยไหม {count} ที่", again)
        for place in event["places"]:
            self.console.print(Text(f"    {place}", "dim"), soft_wrap=True)

    def _on_caught(self, event: dict[str, Any]) -> None:
        self._say(event["actor"], event["note"], ("โดนจับผิด", "bold red"))
        self._thoughts[event["actor"]] = ""

    def _on_appeal(self, event: dict[str, Any]) -> None:
        self._say(event["actor"], f"บอกว่าเทสต์ผิด: {event['answer']}", ("ดูใหม่", "yellow"))

    def _on_appealed(self, event: dict[str, Any]) -> None:
        told = "คนเขียนเทสต์เห็นด้วย แก้เทสต์แล้ว" if event["changed"] else "คนเขียนเทสต์ยืนยันว่าเทสต์ถูก"
        self._say(event["actor"], told, ("", ""))

    def _on_cleared(self, event: dict[str, Any]) -> None:
        if event["finished"]:
            self._say(event["actor"], "ตัวจับผิดหาที่ผิดไม่เจอ", ("รอด", "bold green"))
        else:
            self._say(event["actor"], "ตัวจับผิดหยุดก่อนจะสรุปได้", ("ไม่แน่ใจ", "yellow"))

    def _on_dispute(self, event: dict[str, Any]) -> None:
        many = f" {len(event['notes'])} เรื่อง" if len(event["notes"]) > 1 else ""
        self._say(event["actor"], f"ไม่แก้{many} เพราะ {event['answer']}", ("รอคนตัดสิน", "yellow"))

    def _on_verify(self, event: dict[str, Any]) -> None:
        actor = event["actor"]
        if event["ignored"]:
            self._say(actor, f"แก้ไฟล์ที่ห้ามแตะ ตัดทิ้งแล้ว: {', '.join(event['ignored'])}", ("", ""))
        if event["output"].startswith(UNREADABLE):
            return self._say(actor, "ตอบมาไม่ใช่ภาษาไทยล้วน ขอให้เขียนใหม่", ("", ""))
        if event["ok"] or not self._thoughts.get(actor) or not actor.startswith("fixer"):
            return
        self._say(actor, "บอกว่าเสร็จ แต่ยังไม่ผ่านการตรวจ", ("ยังไม่ผ่าน", "red"))
        self._quote(event["output"])

    def show_proof(self, proof: Proof) -> None:
        """เทสต์ที่ AI เขียน ให้คนอ่านก่อนยืนยัน"""
        self._title("เทสต์ที่ได้")
        self.console.print(Text(proof.note))
        added = proof.patch.decode(errors="replace").splitlines()
        code = "\n".join(line[1:] for line in added if line[:1] == "+" and line[:3] != "+++")
        self.console.print(Text("\n" + ", ".join(proof.files), "dim"))
        lexer = Syntax.guess_lexer(proof.files[0], code) if proof.files else "text"
        self.console.print(Syntax(code, lexer, background_color="default", word_wrap=True))
        if proof.edits:
            self.console.print("\nแก้เทสต์เดิมด้วย เพราะมันคุมแบบเดิมที่ขอให้เปลี่ยน", style="yellow")
            edits = proof.edits.decode(errors="replace")
            self.console.print(Syntax(edits, "diff", background_color="default", word_wrap=True))
        self.console.print(Text("\nรันตอนนี้แล้วล้ม", "dim"))
        self._quote(proof.output)

    def finish(self, result: Result) -> None:
        self._title("ผล")
        if len(result.repairs) > 1:
            table = Table(box=None, padding=(0, 2, 0, 0), header_style="dim")
            for heading in ("", "ผล", "แก้กี่บรรทัด", "รอบ", "โดนจับผิด"):
                table.add_column(heading)
            for repair in result.repairs:
                won = repair is result.winner
                missed = result.missed.get(repair.actor)
                table.add_row(
                    name(repair.actor) + (" ชนะ" if won else ""),
                    f"พลาด {len(missed)} เรื่อง" if missed else "ผ่าน" if repair.solved else "ไม่ผ่าน",
                    str(repair.lines),
                    str(repair.steps),
                    str(len(repair.found) + len(repair.disputes)),
                    style="bold green" if won else "",
                )
            self.console.print(table)
            self.console.print()
            for actor, notes in result.missed.items():
                self.console.print(f"{name(actor)} พลาดเรื่องที่ตัวจับผิดของตัวอื่นเจอ: {', '.join(notes)}")

        patch = _clip(result.patch.decode(errors="replace"), 80)
        if patch:
            self.console.print(Syntax(patch, "diff", background_color="default", word_wrap=True))
            self.console.print()
        if result.winner:
            self.console.print(self._verdict(result))
            self.console.print(Text(result.winner.summary))
            for test in result.cross.against if result.cross else ():
                self.console.print(Text(f"อีกทีมคิดว่า: {test.note}", "yellow"))
            for doubt in result.cross.doubts if result.cross else ():
                self.console.print(Text(doubt.replace("`", ""), "yellow"))
            for dispute in result.winner.disputes:
                self.console.print(Text(f"รอตัดสิน: {dispute.proof.note}", "yellow"))
            for line in result.evidence:
                if line.startswith(CAREFUL):
                    self.console.print(Text(line.replace("**", ""), "yellow"))
        else:
            reasons = sorted({REASONS[repair.reason] for repair in result.repairs})
            self.console.print(Text(f"ยังแก้ไม่ได้ ({', '.join(reasons)})", "bold red"))
            for line in objections(result):
                self.console.print(Text(line, "yellow"))
        used = f"{lasted(result.seconds)}  {result.usage.total:,} token  หลักฐานอยู่ใน {result.folder}"
        self.console.print(Text(used, "dim"))

    def _verdict(self, result: Result) -> Text:
        cross = result.cross
        if not cross:
            return Text("สำเร็จ", "bold green")
        if cross.sure:
            return Text(f"มั่นใจ ผ่านเทสต์ทั้ง {cross.tests} อันของ {cross.teams} ทีม", "bold green")
        return Text(f"แก้แล้ว แต่ยังไม่มั่นใจ ผ่าน {cross.passed} จาก {cross.tests} เทสต์", "bold yellow")

    def _title(self, text: str) -> None:
        self.console.print()
        self.console.rule(text, align="left", style="dim")

    def _say(self, actor: str, text: str, status: tuple[str, str]) -> None:
        role = {"tester": "เขียนเทสต์", "fixer": "แก้", "critic": "จับผิด"}
        said = role[actor.partition("-")[0]] if self._team else name(actor)
        who = f"{self._team}{said}  "
        line = Text.assemble((who, _color(actor)), " ".join(text.split()))
        if status[0]:
            line.append(f"  {status[0]}", status[1])
        self.console.print(line)

    def _quote(self, output: str) -> None:
        if output:
            self.console.print(Padding.indent(Text(_clip(output), "dim"), 4))


def _color(actor: str) -> str:
    number = actor.partition("-")[2]
    if actor.startswith("critic"):
        return "red"
    return COLORS[(int(number) - 1) % len(COLORS)] if number else "bold"


def _clip(text: str, limit: int = 12) -> str:
    """ย่อให้พอดูบนจอ ฉบับเต็มอยู่ใน trace.jsonl"""
    lines = text.splitlines()
    if len(lines) <= limit:
        return text.rstrip()
    head, tail = limit // 2, limit - limit // 2
    hidden = f"... อีก {len(lines) - limit} บรรทัด ..."
    return "\n".join([*lines[:head], hidden, *lines[-tail:]])
