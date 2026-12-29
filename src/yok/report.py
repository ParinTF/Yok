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
DONE = "สิ่งที่ทำ"


def name(actor: str) -> str:
    """ชื่อที่คนอ่านเข้าใจ เช่น fixer-2 เป็น ตัวที่ 2"""
    role, _, number = actor.partition("-")
    words = {
        "planner": "คนวางแผน",
        "tester": "คนเขียนเทสต์",
        "fixer": "ตัวที่",
        "critic": "ตัวจับผิด",
        "team": "ทีมที่",
    }
    return f"{words.get(role, role)} {number}".strip()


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


def lasted(seconds: float) -> str:
    """ใช้เวลาเท่าไร แบบที่คนพูดกัน"""
    return f"{seconds:.0f} วินาที" if seconds < 120 else f"{seconds / 60:.0f} นาที"


def objections(result: Result) -> list[str]:
    """ติดตรงไหนถึงทำไม่ได้ คนอ่านจะได้รู้ว่าต้องเล่าใหม่หรือแก้เทสต์"""
    reasons = dict.fromkeys(repair.objection for repair in result.repairs if repair.objection)
    failed = list(result.missed.values())
    nobody = (
        [note for note in failed[0] if all(note in notes for notes in failed)] if failed else []
    )
    return [
        *(f"ไม่มีคำตอบไหนผ่าน {note}" for note in nobody[:MOST_SAMPLES]),
        *(f"คนแก้บอกว่าเทสต์ผิด: {reason}" for reason in list(reasons)[:MOST_SAMPLES]),
    ]


def _crossed(result: Result) -> str:
    """คำตอบที่เลือกผ่านเทสต์ของทีมอื่นแค่ไหน และเรื่องไหนที่ยังเห็นไม่ตรงกัน"""
    cross = result.cross
    writers = f"ที่ {cross.teams} ทีมเขียนโดยไม่เห็นของกัน"
    if cross.sure:
        lead = f"## มั่นใจ\n\nผ่านเทสต์ทั้ง {cross.tests} อัน{writers}"
    elif cross.teams < 2:
        lead = "## ยังไม่มั่นใจ\n\nมีทีมเดียวที่ทำทัน จึงไม่มีใครช่วยยืนยัน"
    else:
        ask = "เรื่องพวกนี้ยังเห็นไม่ตรงกัน ช่วยดูว่าใครถูก" if cross.against else "แต่ช่วยดูเรื่องนี้ก่อน"
        lead = f"## ยังไม่มั่นใจ\n\nผ่าน {cross.passed} จาก {cross.tests} เทสต์{writers} {ask}"
    doubts = "\n".join(
        f"- {doubt}" for doubt in [*(test.note for test in cross.against), *cross.doubts]
    )
    void = "\n".join(
        f"- {dispute.proof.note}"
        + (f"\n  - คนแก้บอกว่าเทสต์ผิด: {dispute.answer}" if dispute.answer else "")
        for dispute in cross.void
    )
    if void:
        why = "เพราะไม่มีคำตอบไหนผ่าน แม้แต่ของทีมที่เขียนมันเอง"
        void = f"ไม่นับเทสต์ {len(cross.void)} อัน {why}\n\n{void}"
    rows = [
        f"| {name(repair.actor)}{' (เลือก)' if repair is result.winner else ''} | {repair.model} "
        f"| {len(result.missed.get(repair.actor, [])) if repair.solved else 'แก้ไม่สำเร็จ'} "
        f"| {repair.lines} |"
        for repair in result.repairs
    ]
    table = "| | โมเดล | ไม่ผ่านกี่เทสต์ | แก้กี่บรรทัด |\n|---|---|---|---|\n" + "\n".join(rows)
    return "\n\n".join(filter(None, [lead, doubts, void, table]))


def report(job: Job, result: Result) -> str:
    winner = result.winner
    parts = [f"## งาน\n\n{result.title}"]
    if winner:
        parts.append(f"## {DONE}\n\n{winner.summary or 'ดูใน patch'}")
        if result.cross:
            parts.append(_crossed(result))
        parts.append("## หลักฐาน\n\n" + "\n".join(f"- {line}" for line in result.evidence))
    else:
        parts.append("## ผล\n\n" + "\n\n".join(["ยังแก้ไม่ได้", *objections(result)]))

    if winner and winner.disputes:
        parts.append("## รอคนตัดสิน\n\n" + "\n\n".join(_disputes(winner.disputes)))
    if winner and job.critic_rounds and not result.cross:
        found = [f"- เจอระหว่างแก้ และผู้ชนะผ่านแล้ว: {case.note}" for case in result.kept]
        if not winner.reviewed:
            found.append("- หยุดก่อนจะสรุปได้ จึงยังบอกไม่ได้ว่าไม่มีที่ผิดเหลืออยู่")
        parts.append("## ตัวจับผิด\n\n" + "\n".join(found or ["- หาที่ผิดไม่เจอ"]))

    if len(result.repairs) > 1 and not result.cross:
        rows = [
            f"| {name(repair.actor)}{' (ชนะ)' if repair is winner else ''} | {repair.model} "
            f"| {REASONS[repair.reason] if repair.solved else 'ไม่ผ่าน'} "
            f"| {repair.lines} | {repair.steps} |"
            for repair in result.repairs
        ]
        table = "| | โมเดล | ผล | แก้กี่บรรทัด | รอบ |\n|---|---|---|---|---|\n"
        parts.append("## การแข่งขัน\n\n" + table + "\n".join(rows))

    tokens = f"{result.usage.total:,}"
    parts.append(f"ใช้เวลา {lasted(result.seconds)} และ {tokens} token")
    return "\n\n".join(parts) + "\n"
