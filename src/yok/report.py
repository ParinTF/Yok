"""รายงานที่คนอ่านแล้วตัดสินใจได้ ใช้เป็นเนื้อหาของ PR ด้วย"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .session import Job, Result

REASONS = {
    "done": "ผ่าน",
    "max_steps": "ครบจำนวนรอบ",
    "token_budget": "ครบเพดาน token",
}


def name(actor: str) -> str:
    """ชื่อที่คนอ่านเข้าใจ เช่น fixer-2 เป็น ตัวที่ 2"""
    if actor == "tester":
        return "คนเขียนเทสต์"
    role, _, number = actor.partition("-")
    return {"fixer": f"ตัวที่ {number}", "critic": f"ตัวจับผิด {number}"}.get(role, actor)


def report(job: Job, result: Result) -> str:
    winner = result.winner
    parts = [f"## อาการ\n\n{job.bug or 'เทสต์ที่มีอยู่ล้ม'}"]
    if winner:
        parts.append(f"## สิ่งที่แก้\n\n{winner.summary or 'ดูใน patch'}")
    else:
        parts.append("## ผล\n\nยังแก้ไม่ได้")

    if winner:
        proof = [f"- `{command}` ผ่านในสำเนาสะอาดของ repo" for command in result.commands]
        if result.proof:
            files = ", ".join(f"`{file}`" for file in result.proof.files)
            proof.insert(0, f"- เพิ่มเทสต์ {files} ซึ่งล้มก่อนแก้และผ่านหลังแก้")
            if len(result.commands) == 1:
                why = f"เทสต์เดิม `{result.unusable}` ล้มอยู่ก่อนแล้ว" if result.unusable else "ไม่มีเทสต์เดิม"
                proof.append(f"- **ระวัง** {why} เลยยืนยันไม่ได้ว่าส่วนอื่นไม่พังไปด้วย")
        parts.append("## หลักฐาน\n\n" + "\n".join(proof))

    if job.critic_rounds and winner:
        lines = [f"- เจอระหว่างแก้และเพิ่มเป็นเทสต์แล้ว: {case.note}" for case in result.kept]
        lines += [
            f"- **รอคนตัดสิน** ตัวจับผิดบอกว่า: {dispute.proof.note} แต่คนแก้ตอบว่า: {dispute.answer}"
            for dispute in winner.disputes
        ]
        parts.append("## ตัวจับผิด\n\n" + "\n".join(lines or ["- หาเคสที่ยังพังไม่เจอ"]))

    if len(result.repairs) > 1:
        rows = [
            f"| {name(repair.actor)}{' (ชนะ)' if repair is winner else ''} | {repair.model} "
            f"| {REASONS[repair.reason] if repair.solved else 'ไม่ผ่าน'} "
            f"| {repair.lines} | {repair.steps} |"
            for repair in result.repairs
        ]
        table = "| | โมเดล | ผล | แก้กี่บรรทัด | รอบ |\n|---|---|---|---|---|\n"
        parts.append("## การแข่งขัน\n\n" + table + "\n".join(rows))

    tokens = f"{result.usage.total:,}"
    parts.append(f"ใช้เวลา {result.seconds:.0f} วินาที และ {tokens} token")
    return "\n\n".join(parts) + "\n"
