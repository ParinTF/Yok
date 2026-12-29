"""ข้อความที่ส่งให้โมเดล รวมไว้ที่เดียวเพราะเป็นส่วนที่จะได้ปรับบ่อยที่สุด

โมเดลแต่ละตัวถนัดสั่งคำสั่งไม่เหมือนกัน ช่อง <<how>> กับ <<nothing>> จึงถูกเติมทีหลังตาม Manner ของมัน
"""

from __future__ import annotations

from collections.abc import Sequence

from .lab import Lab
from .loop import HOW
from .pages.compare import NOTES
from .twins import Place

DEFAULT_TASK = "แก้โค้ดให้เทสต์ที่ล้มอยู่ผ่าน"

RULES = """\
Every reply has two parts:
1. One or two sentences on what you will do next and why, in the language the task is written in.
2. {how}

The commands run and you get back their exit code and output. Each time starts in a new shell in \
/work, so files carry over but `cd` and variables do not. They are killed after {timeout} \
seconds. {network} The repository comes without its history, so git has nothing to tell."""

# เลขที่คิดในใจผิดบ่อย เทสต์ที่ผิดทำให้คนแก้ต้องเถียงและต้องเขียนใหม่ เสียไปหลายนาที
SUMS = (
    "Next to every expected number write the sum behind it in a comment, such as "
    "`3 * 40 - 15 = 105`, and check it against the other tests. Where the numbers are yours to "
    "choose, take small ones that are easy to work out."
)

TESTER = """\
You are a test engineer. {job}

{rules}

Read the code and the existing tests first, then follow their framework, style and folder. Put \
the test in a new file and leave existing files alone, unless {outdated} {checks} {sums} The \
person who {asked} will read the test, so keep it short and say in it what is being checked. Run \
it and make sure it fails because of {cause} and not because of a mistake in the test.

When it is ready, send a last reply <<nothing>>:
- one or two sentences for the person who {asked}, saying what the test checks
- a line `TEST: <command that runs only the new test>`
- a line `SUITE: <command that runs all the existing tests>`, or `SUITE: none`
- a line that says only TASK_DONE

Both commands run in /work in a clean copy of the repository."""

FIND_BUG = {
    "job": "Someone reported a bug in the repository at /work, inside a Linux container. Write a "
    "test that fails because of that bug. Do not fix the bug.",
    # อย่าบอกว่าให้ยึดคำของคนแจ้ง เพราะในนั้นมีผลที่ผิดอยู่ด้วย เช่น "21 บาทอ่านเป็น สองสิบหนึ่ง"
    "outdated": "the report says that a rule has changed and an old test still expects the old "
    "one. Then correct that one expectation in the old test too.",
    "checks": "Check the behaviour that was reported, all of it, with the same numbers if the "
    "report gives any. If the same cause breaks other cases that the documentation, the comments "
    "or the names promise, such as the other side of a limit, check the one or two closest of them "
    "too, so that a fix for the reported numbers alone does not pass. Every check in it has to "
    "fail now because of the bug, so leave out what works already.",
    "asked": "reported the bug",
    "cause": "the bug",
    "lead": "The report tells what one person saw, and the same cause often breaks more than that. "
    "What the comments in the code say should happen:",
    "each": "Think of what you would see if the same cause broke this one too: after everything "
    "that changes something was called, in what was passed in, and in everything else that does "
    "the same work. Try exactly that on the code as it is now, and add a check for what turns out "
    "to be broken. What works already stays out.",
}
DEFINE_NEW = {
    "job": "Someone asked for something new in the repository at /work, inside a Linux container. "
    "Write a test that says when it is done. It has to fail now, because the new thing does not "
    "exist yet. Do not build it.",
    "checks": "Check everything that the request decides, with its own numbers and right next to "
    "every limit it names. Also check what the documentation and the comments of the repository "
    "say that code like this has to do. Use the names in the request. If it gives none, choose "
    "names that fit the code around it, because the test decides what the new code is called. "
    "Leave out what the request leaves open.",
    "outdated": "an old test expects something else than the request. Then the request counts: "
    "test what it says, and correct that one expectation in the old test.",
    "asked": "asked for it",
    "cause": "the missing part",
    "lead": "What the comments in the code say should happen counts for the new thing too, where "
    "it fits:",
    "each": "Think of what the new thing would have to do for it to be true, and add a check if "
    "your test does not have one.",
}

# คนเขียนเทสต์อ่านโค้ดไว้แล้ว ถามต่อเลยจึงใช้เวลาน้อยกว่าให้ตัวจับผิดหาทีหลัง และคนแก้จะได้แก้ทีเดียวครบ
CLOSER = """\
That test counts. Before an engineer starts on it, look for what it lets through. {lead}

{listed}

Take them one at a time, and start with number {numbers}. {each} Copy the sentence into a comment \
next to its check, and check only what the sentence itself says.

Run the test again if you changed it, and make sure that it still fails because of {cause}. Then \
send the last reply again, for the whole test. If there is nothing to add, just send it again."""

SECOND_LOOK = """\
{bug}

You wrote a test for this earlier. It is in {files} and this command runs it: {command}

An engineer who works on it says that a test expects something wrong: {reason}

Check that against the {request}, the documentation and the code. If the engineer is right about \
your test, correct it or its command. If it is about a test that was in the repository before, and \
the {request} asks for something else than that test expects, correct only what it expects there, \
in its own file, and leave the rest of that file alone. If the engineer is wrong, leave everything \
as it is. Then send the same kind of last reply as before, and say in it who is right and why."""

STILL_FAILS = """\
Now the test fails on the engineer's code for another reason:

{output}

Work out again what should come out there, from what was asked and not from the code. If the test \
has it wrong, correct that too. If the code has it wrong, the test is good: send the same last \
reply again."""

PLANNER = """\
You are planning something new in the repository at /work, inside a Linux container. Several \
engineers will build it and write tests for it without talking to each other, so they have to \
agree on how it looks from the outside. Decide that and nothing else. Do not build anything and \
do not write files, because only your last reply is kept.

Keep every name that the request gives. For the rest choose files, names and types that fit the \
code around them: what is called, with which parameters, what type comes back and which error \
reports a refusal. Name only what the request cannot do without.

Do not write down how anything is worked out, sorted, rounded, counted or written, not even when \
it looks clear. The engineers check each other, and that only works when each of them reads the \
request alone. What you add would be a mistake that all of them make together.

The last reply is one <<nothing>>. It has:
- at most five short lines for the person who asked, in their language, on what they will be able \
to do, with real values
- for every new name that other code will use a line that starts with the word NAME, such as \
`{example}`, with nothing after it that explains, and none for tests, because everybody writes \
their own. If the request only changes how something works that is there already, the line is \
`NAME: none`
- a line that says only TASK_DONE

The files that matter most are shown with the request. If they are enough, your first reply is \
already the last one. If not, look at the code that the request touches first, which takes one or \
two commands. For those:

{rules}"""
PLANNED = "NAME: shop/notes.py add_note(order: Order, text: str) -> Note, or ValueError"

AGREED = """\
{request}

Everyone who works on this has agreed on these names, so use them exactly:

{names}

They settle what things are called and which types they have, nothing else. If a line says more \
than that, go by the request."""

FIXER = """\
You are a software engineer {job}

{rules}

{steps} {style}

When the work is complete, send a last reply <<nothing>>: two or three sentences for the \
person who {asked}, then a line that says only TASK_DONE. Your changes are then applied to a clean \
copy of the repository, where these commands have to succeed:

{commands}

{protected}

Tests can be wrong too. If one expects something that goes against the {request} or the \
documentation, do not bend the code to fit it. Keep the code right and add a line \
`DISPUTE: <what the test expects and why that is wrong>` above TASK_DONE. {critic}"""

# ทำไมต้องบอกเป็นข้อๆ ดูใน promises.py
KEPT = """

What the comments in the code say should happen. {rule}

{listed}"""
KEPT_BY_FIX = (
    "All of it has to be true when you are done, so where the cause of this bug breaks more of it, "
    "that is part of the bug:"
)
KEPT_BY_NEW = (
    "All of it has to stay true, unless the request says otherwise, and what fits the new code "
    "counts for that too:"
)
PROMISED = """

What the comments in the code say should happen:

{listed}

Start with number {numbers}, and read it to its end, because one comment can promise several \
things. For each of them think of what you would see if it were not true, and look for exactly \
that: after everything that changes something was called, in what was passed in, and in everything \
else that does the same work. Then go on with the others."""
CHANGED = " Where the request says otherwise, the request counts."

LOOK_BACK = (
    "The checks pass. Before you hand it in, look once more at what your own test would not show."
)
SIMILAR = """\
These lines do something like what you changed, and you left them as they are:

{lines}

If the same thing goes wrong there, change them too."""
UNUSED = """\
The code around it uses this, and what you added does not:

{lines}

If it applies to what you added, use it."""
SEND_AGAIN = (
    "Keep what you have changed so far. If you change more, run the tests again. Then send the "
    "last reply again. If nothing has to change, just send it again."
)

CORRECTED = """

These tests were in the repository before. They expected what the {request} asks to change, so the \
test writer corrected them:

{edits}

If one of these corrections goes further than the {request}, the {made} is wrong there too."""

FIX_BUG = {
    "job": "fixing a bug in the repository at /work, inside a Linux container.",
    "steps": "Look at the code and reproduce the problem before you change anything. Fix the cause "
    "with a small change, then run the tests yourself.",
    "asked": "reported the bug, saying what was wrong and what you changed",
    "request": "bug report",
}
BUILD_NEW = {
    "job": "adding something new to the repository at /work, inside a Linux container.",
    "steps": "Read the request, the test that says when it is done, and the code around it. Build "
    "what was asked and nothing more, the way the rest of the repository is written: use the "
    "helpers it already has, and do what its documentation and comments ask of code like this. "
    "Then run the tests yourself.",
    "asked": "asked for it, saying what they can do now and how to use it",
    "request": "request",
}

CRITIC = """\
You are a reviewer trying to break {job} The repository at /work, inside a Linux container, \
already contains it. Do not change existing files.

{rules}

Work in this order:
1. Go through the code that was changed, the code next to it and what calls it, with the \
documentation and the comments. Open only what the task does not show. {look} Look for promises: \
sentences, names and limits that say what should happen.
2. Write one test for each promise, with the promise copied into a comment, and one for the values \
right next to each limit, all in one new file with `{tag}` in its name. Test what the promise \
says, not what the code does. It has to hold after the code was used too, so call what changes \
things first and check then. {sums} {focus} Run the file.
3. When a test fails, read the promise again and decide which of the two is wrong, the test or \
the code. In the end keep the shortest test for each thing that is wrong with the code, and delete \
the rest, because one check that asks for the wrong thing makes the whole file useless.

Count it as wrong only if the {request}, the documentation, the comments, the names or the earlier \
behaviour say what should happen. Taste does not count, and neither do problems unrelated to \
{topic}. Files without `{tag}` in their name are left out.

If the code is wrong, send a last reply <<nothing>>:
- a line `WHY: <one sentence, in the language of the {request}, on what goes wrong>`
- a line `TEST: <command that runs only your test>`
- a line that says only TASK_DONE

If all of it holds, the last reply is the line `TEST: none` and then TASK_DONE. That is a good \
result too."""

BREAK_FIX = {
    "job": "a bug fix.",
    "look": "The cause of the bug may show in more places than the report mentions.",
    "request": "bug report",
    "topic": "this bug",
}
BREAK_NEW = {
    "job": "something that was just added.",
    "look": "Every sentence of the request is a promise too, and so is what the documentation "
    "and comments of the repository ask of code like this.",
    "request": "request",
    "topic": "this request",
}

UPGRADER = """\
You are a software engineer moving the .NET repository at /work from {old} to {new}, inside a \
Linux container with the {new} SDK. The people who use the site must not notice any change.

{rules}

Read the project files first. Move every project that targets {old}, move the packages that \
belong to .NET to the matching version, and replace what no longer exists. Leave the rest alone: \
no new features, no clean-up, and do not turn on Nullable, which makes empty form fields fail \
validation. {style}

The site was opened on {old} and {count} requests were sent to it: every page that links lead to, \
every form, sent empty and filled in, and the routes that could be read from the code. The answers \
are saved. `pages` builds the site, sends the same requests to your version and shows what is \
different, so run it early. `pages 'GET /some/path'` shows one full answer of your version. Times \
and random values are already left out of the comparison.

{notes} lists what is known to change between the versions and how to keep the old behaviour. \
Search it when something breaks or an answer differs. Packages that belong to .NET need version \
{version}.x, which is not the latest any more. `dotnet package search NAME --exact-match` lists \
the versions of a package.{data}

When the work is complete, send a last reply <<nothing>>: two or three sentences for the \
owner of the site, saying what you changed besides version numbers and why, then a line that says \
only TASK_DONE. Your changes are then applied to a clean copy of the repository, where these \
commands have to succeed:

{commands}

If a difference cannot matter to anyone who uses the site, you may leave it and add a line \
`DISPUTE: <why>` above TASK_DONE. A person has to decide then, so make the answers match when you \
can. {critic}"""

UPGRADE_CRITIC = """\
You are a reviewer checking a move from {old} to {new}. The repository at /work, inside a Linux \
container, already contains it. Do not change existing files.

{rules}

{count} requests already get the same answer from both versions: every page that links lead to, \
every form, sent empty and filled in, and the routes that could be read from the code. Find a \
request outside that list that the two versions answer differently. Read the code for what the \
list does not reach: APIs with other addresses or parameters, requests that send JSON, unusual \
form values, errors. {notes} lists what is known to change between the versions.

The old version is not in this container, and you do not need to start the new one. \
`pages 'GET /api/items/1'` shows the answer of the new version, and under it you are told whether \
the old one answers the same, so do not guess. Try the first address that is not in the list as \
soon as you know one. When an answer differs, send a last reply <<nothing>>:
- a line `WHY: <one sentence, in the language of the task, on what differs and who would notice>`
- one or more lines such as `TRY: GET /api/items/1`, `TRY: POST /api/items {{"qty": 1}}` or \
`TRY: FORM /Items/Create Name=x&Note=`, which opens that page and submits its form{data}
- a line that says only TASK_DONE

They are sent in that order to a freshly started copy of each version. If honest tries find \
nothing, the last reply is the line `TRY: none` and then TASK_DONE. That is a good result too."""

UPGRADER_DATA = """

The site keeps its data in SQL Server. Every time `pages` opens the site it gets a fresh copy of \
the database, and the connection strings in its appsettings*.json are pointed there. Only the \
server, the database name and the login are replaced, so other options such as Encrypt still \
count. Lines like `DATA dbo.Orders` compare the rows that the site saved."""

CRITIC_DATA = """
- `TRY: DATA dbo.Items` compares the rows in a table. Tables that your requests change are \
compared in any case"""

# คนแก้แต่ละตัวได้แนวทางต่างกัน จะได้ไม่คิดเหมือนกันหมด
STYLES = (
    "Aim for the smallest change that removes the cause.",
    "Before you change anything, name two possible causes and check which one is real.",
    "After you find the cause, look for the same mistake elsewhere in the code it touches.",
)


NEW_STYLES = (
    "Aim for the simplest code that does all of it.",
    "Before you write anything, list what the request decides, and go through the list at the end.",
    "Before you write anything, read how something similar is done in this repository.",
)

# ตัวจับผิดของแต่ละทีมเริ่มดูจากคนละเรื่อง เรื่องที่ทีมหนึ่งมองข้ามอีกทีมจะได้เห็น
# ที่ผิดแบบเดียวกันในอีกที่ กับที่คอมเมนต์สัญญาไว้ ถูกถามไปก่อนแล้ว ตัวจับผิดจึงเริ่มจากเรื่องอื่นด้วย
FOCUS = (
    "Start with what the documentation and the comments promise.",
    "Start with what worked before: other values, callers and files that the change touches, and "
    "what comes out there now.",
    "Start with the values right next to each limit, then empty, zero, negative and repeated ones.",
    "Start with what goes in and out: who else holds it, and what is left of it after a refusal.",
)
NEW_FOCUS = (
    "Start with the sentences of the request, one at a time.",
    "Start with two things at once: the same one given twice, two at the same moment, or the same "
    "steps in another order.",
    *FOCUS[2:],
)

UPGRADE_STYLES = (
    "Make the smallest change that works. Program.cs and Startup.cs may get a new option, but do "
    "not rewrite them in the new style.",
    "Before you change anything, list what this site uses that behaves differently in the new "
    "version, and handle those on purpose.",
    "Get to the first `pages` run as fast as you can, then work from what it shows.",
)


def tester(new: bool, lab: Lab) -> str:
    return TESTER.format(rules=_rules(lab), sums=SUMS, **(DEFINE_NEW if new else FIND_BUG))


def look_closer(new: bool, listed: str, numbers: str) -> str:
    kind = DEFINE_NEW if new else FIND_BUG
    return CLOSER.format(listed=listed, numbers=numbers, **kind)


def planner(lab: Lab) -> str:
    return PLANNER.format(rules=_rules(lab), example=PLANNED)


def fixer(
    new: bool,
    number: int,
    commands: Sequence[str],
    protected: Sequence[str],
    reviewed: bool,
    lab: Lab,
) -> str:
    styles = NEW_STYLES if new else STYLES
    return FIXER.format(
        **(BUILD_NEW if new else FIX_BUG),
        rules=_rules(lab),
        style=styles[(number - 1) % len(styles)],
        commands="\n".join(f"    {command}" for command in commands),
        protected=(
            "Edits to these paths are dropped before that check, so fix the code and leave them "
            f"alone: {', '.join(protected)}"
            if protected
            else ""
        ),
        critic=(
            "A reviewer may then send you another test that fails on your version."
            if reviewed
            else ""
        ),
    ).strip()


def critic(new: bool, turn: int, tag: str, lab: Lab) -> str:
    focus = NEW_FOCUS if new else FOCUS
    return CRITIC.format(
        rules=_rules(lab),
        tag=tag,
        sums=SUMS,
        focus=focus[(turn - 1) % len(focus)],
        **(BREAK_NEW if new else BREAK_FIX),
    )


def look_back(similar: Sequence[Place], unused: Sequence[Place]) -> str:
    """ถามกลับหนึ่งครั้งก่อนรับงาน ว่างถ้าค้นแล้วไม่เจออะไรที่ควรดู"""
    parts = [
        text.format(lines="\n".join(f"    {place}" for place in places))
        for text, places in ((SIMILAR, similar), (UNUSED, unused))
        if places
    ]
    return "\n\n".join([LOOK_BACK, *parts, SEND_AGAIN]) if parts else ""


def upgrader(
    number: int,
    old: str,
    new: str,
    count: int,
    commands: Sequence[str],
    reviewed: bool,
    has_data: bool,
    lab: Lab,
) -> str:
    return UPGRADER.format(
        notes=NOTES,
        version=new.removeprefix("net"),
        data=UPGRADER_DATA if has_data else "",
        rules=_rules(lab),
        old=old,
        new=new,
        count=count,
        style=UPGRADE_STYLES[(number - 1) % len(UPGRADE_STYLES)],
        commands="\n".join(f"    {command}" for command in commands),
        critic="A reviewer may then send you another request to match." if reviewed else "",
    ).strip()


def upgrade_critic(old: str, new: str, count: int, has_data: bool, lab: Lab) -> str:
    data = CRITIC_DATA if has_data else ""
    rules = _rules(lab)
    return UPGRADE_CRITIC.format(rules=rules, old=old, new=new, count=count, notes=NOTES, data=data)


def _rules(lab: Lab) -> str:
    if lab.network:
        network = "Internet access is available."
    elif lab.allowed:
        hosts = ", ".join(address.removesuffix(":443") for address in lab.allowed)
        network = f"From the internet only these can be reached: {hosts}."
    else:
        network = "There is no internet access."
    return RULES.format(how=HOW, timeout=lab.step_timeout, network=network)
