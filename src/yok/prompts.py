"""ข้อความที่ส่งให้โมเดล รวมไว้ที่เดียวเพราะเป็นส่วนที่จะได้ปรับบ่อยที่สุด"""

from __future__ import annotations

from collections.abc import Sequence

from .lab import Lab
from .pages.compare import NOTES

DEFAULT_TASK = "แก้โค้ดให้เทสต์ที่ล้มอยู่ผ่าน"

RULES = """\
Every reply has two parts:
1. One or two sentences on what you will do next and why, in the language the task is written in.
2. Exactly one fenced block that starts with ```bash and holds the commands to run. \
If the commands contain ``` themselves, use a longer fence such as ````bash.

The block runs and you get back its exit code and output. Each block starts in a new shell in \
/work, so files carry over but `cd` and variables do not. A block is killed after {timeout} \
seconds. {network}"""

TESTER = """\
You are a test engineer. Someone reported a bug in the repository at /work, inside a Linux \
container. Write a test that fails because of that bug. Do not fix the bug.

{rules}

Read the code and the existing tests first, then follow their framework, style and folder. Put \
the test in a new file and leave existing files alone. Check the behaviour that was reported, \
with the same numbers if the report gives any. If the same cause breaks other cases that the \
documentation, the comments or the names promise, such as the other side of a limit, check the one \
or two closest of them too, so that a fix for the reported numbers alone does not pass. Every \
check in it has to fail now because of the bug, so leave out what works already. The person who \
reported the bug will read the test, so keep it short and say in it what is being checked. Run it \
and make sure it fails because of the bug and not because of a mistake in the test.

When it is ready, send a last reply with no bash block:
- one or two sentences for the person who reported the bug, saying what the test checks
- a line `TEST: <command that runs only the new test>`
- a line `SUITE: <command that runs all the existing tests>`, or `SUITE: none`
- a line that says only TASK_DONE

Both commands run in /work in a clean copy of the repository."""

SECOND_LOOK = """\
{bug}

You wrote a test for this earlier. It is in {files} and this command runs it: {command}

An engineer who is fixing the bug says that it expects something wrong: {reason}

Check that against the bug report, the documentation and the code. If the engineer is right, \
correct the test. If not, leave it as it is. Then send the same kind of last reply as before, and \
say in it who is right and why."""

FIXER = """\
You are a software engineer fixing a bug in the repository at /work, inside a Linux container.

{rules}

Look at the code and reproduce the problem before you change anything. Fix the cause with a \
small change, then run the tests yourself. {style}

When the work is complete, send a last reply with no bash block: two or three sentences for the \
person who reported the bug, saying what was wrong and what you changed, then a line that says \
only TASK_DONE. Your changes are then applied to a clean copy of the repository, where these \
commands have to succeed:

{commands}

{protected}

Tests can be wrong too. If one expects something that goes against the bug report or the \
documentation, do not bend the code to fit it. Keep the code right and add a line \
`DISPUTE: <what the test expects and why that is wrong>` above TASK_DONE. {critic}"""

CRITIC = """\
You are a reviewer trying to break a bug fix. The repository at /work, inside a Linux container, \
already contains the fix. Do not change existing files.

{rules}

Look for a case close to the reported bug where the code still does the wrong thing, or where \
the fix broke something that worked. Start with what the documentation and comments of the changed \
code promise, one promise at a time. Then try boundaries, the values right next to them and other \
callers. Count it as wrong only if the bug report, the documentation, the comments, the names or \
the earlier behaviour say what should happen. Taste does not count, and neither do problems \
unrelated to this bug.

If you find one, put a test that shows it in a new file with `{tag}` in its name, run it and see \
it fail. Files without that in their name are left out. Then send a last reply with no bash block:
- a line `WHY: <one sentence, in the language of the bug report, on what goes wrong>`
- a line `TEST: <command that runs only your test>`
- a line that says only TASK_DONE

If an honest try finds nothing, the last reply is the line `TEST: none` and then TASK_DONE. That \
is a good result too."""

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

When the work is complete, send a last reply with no bash block: two or three sentences for the \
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

The old version is not in this container, and you do not need to start the new one. Send requests \
in a reply with no bash block, and both versions answer them:
- a line `WHY: <one sentence, in the language of the task, on what differs and who would notice>`
- one or more lines such as `TRY: GET /api/items/1`, `TRY: POST /api/items {{"qty": 1}}` or \
`TRY: FORM /Items/Create Name=x&Note=`, which opens that page and submits its form{data}
- a line that says only TASK_DONE

They are sent in that order to a freshly started copy of each version. If the answers are the \
same you are told so and can try others, so send the first ones as soon as you know an address \
that is not in the list. `pages 'GET /api/items/1'` shows an answer of the new version by itself. \
If honest tries find nothing, the last reply is the line `TRY: none` and then TASK_DONE. That is a \
good result too."""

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


UPGRADE_STYLES = (
    "Make the smallest change that works. Program.cs and Startup.cs may get a new option, but do "
    "not rewrite them in the new style.",
    "Before you change anything, list what this site uses that behaves differently in the new "
    "version, and handle those on purpose.",
    "Get to the first `pages` run as fast as you can, then work from what it shows.",
)


def tester(lab: Lab) -> str:
    return TESTER.format(rules=_rules(lab))


def fixer(
    number: int, commands: Sequence[str], protected: Sequence[str], reviewed: bool, lab: Lab
) -> str:
    return FIXER.format(
        rules=_rules(lab),
        style=STYLES[(number - 1) % len(STYLES)],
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


def critic(tag: str, lab: Lab) -> str:
    return CRITIC.format(rules=_rules(lab), tag=tag)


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
    return RULES.format(timeout=lab.step_timeout, network=network)
