"""รายงานที่คนอ่านแล้วตัดสินใจได้ ใช้เป็นเนื้อหาของ PR ด้วย"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from typing import TYPE_CHECKING

from .agents import Dispute, Proof

if TYPE_CHECKING:
    from .session import Job, Result

REASONS = {
    "done": "ผ่าน",
    "max_steps": "ครบจำนวนรอบ",
    "token_budget": "ครบเพดาน token",
    "stuck": "วนอยู่กับที่",
}

MOST_SAMPLES = 3  # ตัวอย่างของแต่ละเรื่องที่รอคนตัดสิน
CAREFUL = "**ระวัง**"  # นำหน้าหลักฐานที่คนควรดูเอง


def name(actor: str) -> str:
    """ชื่อที่คนอ่านเข้าใจ เช่น fixer-2 เป็น ตัวที่ 2"""
    if actor == "tester":
        return "คนเขียนเทสต์"
    role, _, number = actor.partition("-")
    return {"fixer": f"ตัวที่ {number}", "critic": f"ตัวจับผิด {number}"}.get(role, actor)


def _disputes(disputes: Sequence[Dispute]) -> Iterator[str]:
    """เรื่องที่คนแก้ให้เหตุผลเดียวกันบอกรวมกันครั้งเดียว พร้อมตัวอย่างให้คนดูเอง"""
    groups: dict[str, list[Proof]] = {}
    for dispute in disputes:
        groups.setdefault(dispute.answer, []).append(dispute.proof)
    for answer, proofs in groups.items():
        listed = "\n".join(f"- {proof.note}" for proof in proofs)
        samples = list(dict.fromkeys(proof.output for proof in proofs))[:MOST_SAMPLES]
        shown = "\n\n".join(f"```diff\n{sample}\n```" for sample in samples)
        yield f"คนแก้บอกว่า: {answer}\n\n{listed}\n\n{shown}"


def objections(result: Result) -> list[str]:
    """เหตุผลที่คนแก้บอกว่าเทสต์เองที่ผิด คนอ่านจะได้รู้ว่าต้องเล่าอาการใหม่หรือแก้เทสต์"""
    reasons = dict.fromkeys(repair.objection for repair in result.repairs if repair.objection)
    return [f"คนแก้บอกว่าเทสต์ผิด: {reason}" for reason in reasons]


def report(job: Job, result: Result) -> str:
    winner = result.winner
    parts = [f"## งาน\n\n{result.title}"]
    if winner:
        parts.append(f"## สิ่งที่แก้\n\n{winner.summary or 'ดูใน patch'}")
        parts.append("## หลักฐาน\n\n" + "\n".join(f"- {line}" for line in result.evidence))
    else:
        parts.append("## ผล\n\n" + "\n\n".join(["ยังแก้ไม่ได้", *objections(result)]))

    if winner and winner.disputes:
        parts.append("## รอคนตัดสิน\n\n" + "\n\n".join(_disputes(winner.disputes)))
    if winner and job.critic_rounds:
        found = [f"- เจอระหว่างแก้ และผู้ชนะผ่านแล้ว: {case.note}" for case in result.kept]
        if not winner.reviewed:
            found.append("- หยุดก่อนจะสรุปได้ จึงยังบอกไม่ได้ว่าไม่มีที่ผิดเหลืออยู่")
        parts.append("## ตัวจับผิด\n\n" + "\n".join(found or ["- หาที่ผิดไม่เจอ"]))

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
