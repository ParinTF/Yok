# yok

[ภาษาไทย](README.th.md)

[![test](https://github.com/ParinTF/Yok/actions/workflows/test.yml/badge.svg)](https://github.com/ParinTF/Yok/actions/workflows/test.yml)

AI agents that have to prove their work. yok does three jobs:

- **Fix a bug.** Describe it in plain words. One agent writes a test that fails because of the bug, another makes it pass, and a third tries to break the result.
- **Add something new.** Say what you want. The test comes first here too, and says when it is done.
- **Upgrade a .NET site.** yok records what the site answers on .NET Core 3.1 and what it saves in SQL Server. Agents then move the code to .NET 10 until both are the same.

Several teams can do the same job without seeing each other. Then every test that any of them wrote is run on every answer. If one answer passes them all, yok says that it is sure. If none does, it says that too, and shows what the teams disagree on. Your files are not touched until you say so.

![Five teams in the yok web page, above a table of which answer passes which test](docs/teams.png)

This is a real run with an open model. A new cart shows the items of the previous customer. Teams 1 and 4 fixed that and stopped. The reviewers of the other three noticed that a cart also changes the list it was loaded from, and their tests fail on those two answers (red crosses). yok took the answer of team 2 and said that it was sure.

The name comes from ยกเครื่อง, Thai for overhauling an engine. The interface is in Thai.

## Try it without an API key

You need [Docker Desktop](https://www.docker.com/products/docker-desktop/) running and [uv](https://docs.astral.sh/uv/).

```
git clone https://github.com/ParinTF/Yok
cd Yok
uv run yok demo --web
uv run yok demo upgrade --web
```

The model's answers in the demos are written in advance. Every command, test and page runs for real in Docker. The upgrade demo downloads both .NET SDKs the first time, about 600 MB.

To see it without cloning anything: `uvx --from git+https://github.com/ParinTF/Yok yok demo --web`

## Use it with a real model

**With an API key.** Put a key from [platform.claude.com](https://platform.claude.com) in a file named `.env`:

```
ANTHROPIC_API_KEY=your-key
```

**With an open model on your own machine.** No key, and no code leaves the machine. Start a server that speaks the OpenAI API, such as [llama.cpp](https://github.com/ggml-org/llama.cpp). This model runs without a graphics card on a machine with 16 GB of memory. It needs 24 GB of disk, because it looks words up in a table that does not have to be in memory:

```
llama-server -hf unsloth/Qwen4-35B-A3B-GGUF:UD-IQ2_XXS --no-mmproj --jinja --port 8080 -c 40960 -n 6000 --reasoning-budget 2048 --load-mode mmap --lazy-mode on -ot per_layer_token_embd=CPU
```

In the commands below, leave out `--env-file .env` and add `--base-url http://localhost:8080/v1 --model qwen4 --review-tokens 6000`. [How good is it](#how-good-is-it) shows what to expect.

### Fix a bug

yok shows you the test it wrote and waits for you to agree before anything gets fixed.

```
cp -r examples/buggy-shop my-shop
uv run --env-file .env yok fix my-shop "Buying exactly 10 items gives no discount" --critic
uv run yok apply
```

With `--critic` another agent looks for mistakes before you see the result. It takes longer, and it is worth the wait.

![A finished bug fix in the yok web page](docs/demo.png)

This is the demo of the same bug. The first fixer (pink) passed every test with a sloppy change. The reviewer then showed that 9 items had started getting the discount too, and sent it back (red cross). The second fixer (yellow) won with a two-line change.

The first time it sees a repository, yok installs what the tests need and keeps the result as an image. It knows Python, TypeScript and JavaScript with npm, pnpm or yarn, Go, and C#. For other languages, pass `--image` and `--setup`.

### Add something new

```
uv run --env-file .env yok add my-shop "Coupon NEW50 takes 50 baht off when the total is 300 or more" --critic
```

Give real numbers and say what should happen when it is refused, because the test is written from what you say.

### Let several teams do it

```
uv run --env-file .env yok fix my-shop "Buying exactly 10 items gives no discount" --teams 3
```

A team is a test writer, a fixer and a reviewer. For something new the teams first agree on names, so that they can run each other's tests. Nobody asks you about the tests here, so look at the table in the result: a row that some answers fail is where the request was not clear, or where most of them missed something.

### Upgrade a site

```
uv run --env-file .env yok upgrade path/to/repo --beast
uv run yok apply
```

![An upgrade in the yok web page: the new version builds, but four of eleven pages show a different year](docs/upgrade.png)

This is the upgrade demo after the first build that passed. Changing two version numbers was enough for the compiler, but on a site in Thai the date field went from the Buddhist year 2570 to 2027, without any error. The agent has to put that back before its work counts.

yok follows every link, sends every form it finds, empty and filled in, and tries the addresses it can read from the code, such as an API that only JavaScript calls. The repository does not need any tests. If it has some that pass on the old version, they have to pass on the new one too. The agents also get [notes](src/yok/notes.md) on what is known to change between the versions.

| To | Add to `upgrade` |
|---|---|
| Compare something that was not found | `--visit /api/orders/1` |
| Log in before looking around | `--visit "FORM /login User=demo&Password=demo"` |
| Give the site a setting it needs | `--env Name=value` |
| Use another time zone than this machine's | `--env TZ=Asia/Bangkok` |
| Pick one of several sites | `--project src/Shop/Shop.csproj` |

The model can read these values, so use test accounts only.

If the site uses SQL Server, add a script or a backup for it to start from. SQL Server Management Studio makes such a script with Generate Scripts, set to "Schema and data". Agents can read what is in it, so use test data only.

```
uv run --env-file .env yok upgrade path/to/repo --db database.sql --accept-eula
```

yok opens SQL Server Developer in a container, points the connection strings in `appsettings*.json` there and gives every run a fresh copy of the data. What the site saves is compared row by row, so a change that no page shows is found too. `--accept-eula` says that you accept [Microsoft's terms](https://go.microsoft.com/fwlink/?LinkId=746388). There is a site to try it on in [`examples/leave-desk`](examples/leave-desk).

### For all of them

| To | Add |
|---|---|
| Have another agent review the work | `--critic` |
| Race three agents | `--racers 3` |
| Do both | `--beast` |
| Watch it live in the browser | `--web` |
| Race different models | `--racers 2 --model claude-sonnet-5-6 --model claude-opus-5-6` |
| Use a model you host yourself | `--base-url http://localhost:8080/v1 --model qwen4` |

## Give it a job from your phone

[Open an issue with the yok form](https://github.com/ParinTF/Yok/issues/new?template=yok.yml), or put the label `yok` on any issue. A [workflow](.github/workflows/issue.yml) then lets five teams work on it, each on a machine of its own at GitHub. Nobody waits for the slowest: it is enough when four have an answer and two of those are reviewed. One comment shows how far every team is. In the end the issue gets what was changed, whether yok is sure, the evidence, a link to review and a replay of every step that opens on the phone.

If it is not what you meant, or you want more, reply in the issue. yok goes on from there and updates the same pull request. What you write while the teams are still at work is taken up when they are done.

The form can also move a .NET site to .NET 10. Say which folder the site is in, and list pages that no link leads to, one per line. Two teams then do the [upgrade](#upgrade-a-site), and the first one whose pages all answer as before wins. A small site takes about an hour. If the site uses SQL Server, tick the box that accepts Microsoft's terms. If that folder has one `.sql` or `.bak` file, the database starts from it.

It uses the secret `ANTHROPIC_API_KEY` if there is one. Then there are two teams, because each of them costs money. Without it, the open model from above runs on the CPU of the runners, which is free for public repositories and takes 30 to 60 minutes, sometimes longer. The variable `YOK_TEAMS` in the settings of the repository changes the number of teams. Only the owner can start it with the form, only people with rights in the repository can add a label, and only their replies are read.

For your own repository, add this as `.github/workflows/yok.yml` and create a label named `yok`. An issue that also has GitHub's label `enhancement` asks for something new, any other reports a bug:

```yaml
name: yok
on:
  issues:
    types: [labeled]
  issue_comment:
    types: [created]
jobs:
  fix:
    uses: ParinTF/Yok/.github/workflows/issue.yml@main
    permissions: { contents: write, issues: write, pull-requests: write }
    secrets:
      ANTHROPIC_API_KEY: ${{ secrets.ANTHROPIC_API_KEY }}
```

A private repository needs the API key, because its runners are too small for the open model. To get a pull request instead of a link that opens one, turn on "Allow GitHub Actions to create and approve pull requests" in the settings of the repository.

The same works from your own machine with [gh](https://cli.github.com) logged in: `yok issue owner/repo#12` does one issue, and `yok watch owner/repo` keeps doing every open issue labelled `yok`.

## How good is it?

The folder [`exam`](exam) has 52 tasks with known answers: 33 bugs in Python, C#, TypeScript and Go, twelve things to add, five rules to change although old tests still check them, and two .NET upgrades, one with SQL Server. Results are marked with tests that neither the agents nor yok get to see. In most of the bugs the same mistake also sits somewhere that the report does not mention, and only the code or its comments give it away.

The open model from above did them on GitHub's free machines, the way the form does it: five teams, judged when four have an answer and two of those are reviewed. For the exam all of them ran to the end, but nothing after that moment counts.

| | Right | yok was sure | Of those, right | Minutes on average |
|---|---|---|---|---|
| 33 bugs | 31 | 26 | 25 | 37 |
| 12 things to add | 10 | 11 | 9 | 42 |
| 5 rules to change | 5 | 3 | 3 | 35 |

Opening the machines and judging adds about five minutes. The workflow always downloads the same version of the model, because files can change behind their name. One agent with a reviewer did both upgrades twice. All four came out right, in 42 to 80 minutes.

Twelve of the tasks were kept aside while yok was improved, and each was run once. They are the fairest test, because the others showed what to improve:

| | Right | yok was sure | Of those, right | Minutes on average |
|---|---|---|---|---|
| 12 new tasks | 12 | 11 | 11 | 37 |
| 38 older tasks | 34 | 29 | 26 | 39 |
| The same 38, version before | 32 | 24 | 22 | 39 |

The older ones were run many times while yok was changed, and the table shows the last round. Two or three tasks come out differently from one round to the next, so a difference of that size is luck.

Three of the four wrong answers are ones that yok was sure of. In one task every team read "at most this many in any window of time" as a window that starts over. They are all the same model, so they can all make the same mistake. In the other two some teams had it right, but nobody's test showed where the answers differ. One takes the day from the time zone of whoever asks instead of the shop's, and one is a satang off on some amounts, because it rounds a discount before it subtracts it.

The repositories in the exam are small, a few files each, and were written for it, so nothing here says how yok does on a big one. Read what was changed before you use it, above all with a small model.

To measure another model, run `uv run yok exam --teams 3` with the options for that model, or start the `exam` workflow in the Actions tab. Claude has not been measured yet, because that needs an API key.

## How it works

```mermaid
flowchart LR
  bug([Bug or wish]) --> tester[Test writer]
  tester -->|failing test| you{You agree?}
  you -->|change it| tester
  you -->|yes| fixers[Fixers, one container each]
  old([Old site, running]) -->|its answers| fixers
  fixers -->|the test itself is wrong| tester
  fixers -->|passes in a clean copy| critic[Reviewer]
  critic -->|a case that is still wrong| fixers
  critic -->|nothing found| judge[Judge]
  others([The same from other teams]) --> judge
  judge --> patch([Patch or pull request])
```

Every agent is the same small loop in [`loop.py`](src/yok/loop.py) with different instructions: ask the model, run the commands it sends, return the output, repeat. What counts as done is ordinary code, in [`bugs.py`](src/yok/bugs.py) and [`upgrade.py`](src/yok/upgrade.py). So is the judge, in [`teams.py`](src/yok/teams.py).

## Decisions worth explaining

**"Done" is a claim, not a result.** When a model says it is finished, its patch goes into a new container built from the original repository and is checked there. Anything it installed or changed in its own container cannot help it pass.

**A test has to fail first.** A test from the test writer or the reviewer only counts if it fails in a clean copy, in a new file, for a command that actually runs. Otherwise it is sent back with the reason. Changes a fixer makes to test files are dropped.

**An old test can be out of date.** A request often changes what a test in the repository still expects, and then no code can pass both. Fixers may not touch tests, so the test writer corrects the old one, and only if the corrected test fails on the code as it was. Taking out the check that is in the way does not work, because the rest would still pass. The reviewer sees what was corrected, other teams can disagree, and the report says which file it was.

**The old site is the answer key.** Nobody has to write down what each page should say. yok opens the old version twice, at different times of the same day. Whatever differs between the two, such as clocks and random tokens, is left out. Everything else has to match, including the rows saved in the database.

**The reviewer needs evidence too.** For a bug it has to bring a test that fails. For an upgrade it has to name a request, which yok sends to both versions. In the demo it reads the code and finds an API that yok had not found by itself.

**Several teams, because one cannot see what it missed.** A model that overlooks something overlooks it twice, in the test and in the code, so its own test passes. Another team that works apart often catches it.

**Agreement counts, not just passed tests.** The judge runs every test on every answer. Answers that pass exactly the same tests form a group, and the group with the most answers times passed tests wins, as in [CodeT](https://arxiv.org/abs/2207.10397). Otherwise a team that misunderstood the request could win with a test that only its own answer passes. Within the group the judge takes the answer that touches the most existing files, because a mistake that only one team noticed in another file is usually real. If there are several, it prefers one that its own team finished checking. It says "sure" only when that answer passes every test that counts, from at least two teams, when it or an answer like it has been reviewed to the end, and when no other answer in the group changed a file that it left alone.

**Two questions before anybody reviews.** A small model stops at the first thing that works, but it often knows better when asked. So the test writer is asked once which sentences in the comments its test does not check, before anything is fixed. After that question its tests caught 45 of 98 wrong answers instead of 20. The fixer is asked once about lines that do the same thing as the ones it changed and were left alone. Finding them is ordinary code, in [`twins.py`](src/yok/twins.py), and takes no time. Of 19 wrong answers 13 came back right, and one of 55 right ones came back wrong.

**Two reviews are enough.** A review takes a team as long as everything before it, and since the two questions above it rarely changes which answer wins. Judged again from stored answers, 38 tasks came out equally well after two reviews as after four, about ten minutes sooner.

**The plan settles names and nothing else.** Before the teams build something new they agree on names and types, so that they can run each other's tests. The planner used to write more than that. Once it said how to sort, and was wrong. All five teams followed it, and yok was sure. Now every team has to read everything else in the request for itself.

**A comment is a promise.** Five reviewers in a row read a comment that said a list would not be changed, and none of them tried it. So yok pulls such sentences out of the code, shows them to the fixers, and lets the reviewer of every team start with a different one. On ten fixes that were only half right, reviewers used to name what was still wrong 64% of the time. With the list it is 82%.

**The reviewer can be wrong.** A fixer may argue that something should stay different. That does not block the work, but it is listed in the report for a person to settle. A page that crashes cannot be argued away.

**So can the test.** Small models sometimes write a test that asks for the wrong thing, and a fixer that has to pass it then breaks correct code. If a fixer objects, the test writer looks again and can try the corrected test on the fixer's work. The test still has to fail on the old code, and the report says that it was changed and why. Between teams, a test that no answer passes, not even the one of the team that wrote it, does not count, but the report lists it.

**Every reviewer's case is used on every fixer.** Before choosing a winner, the judge runs all the cases found in the race against all the results. The smallest patch in the upgrade demo loses this way.

**One tool.** Models can run bash and nothing else. A server that offers tool calling gets it as a tool, and any other gets it as a block in plain text, so small models that you host yourself work too. Some use the tool in every reply, even to say that they are done, and then keep saying it. So that counts even when a command comes with it.

**Limits on damage.** Containers have no network, no extra privileges, and limits on memory, processes and time. During an upgrade they can reach NuGet and the package sources the repository already names, through a gate that refuses everything else. Text from GitHub issues can come from anyone, so those jobs may not touch `.github/`, where a new workflow would run as soon as it was pushed.

**Limits on cost.** Each agent stops after 30 steps, and a job stops at 500,000 tokens per racer.

## Tried on a real site

[Miniblog.Core](https://github.com/madskristensen/Miniblog.Core) at `b911eea`, logged in, 44 requests. The first version that compiled crashed on 33 of them: one package called code that .NET 10 no longer has, and another needed a library that used to come along by itself. In the end 34 answers were identical. The other 10 were left for a person, all for the same reason: the old HTML minifier garbles the `+` in a share link and the new one does not. Along the way the reviewer asked both versions for `/serviceworker` and caught a package update that had changed it.

As in the demos, the agents' replies in that run were written in advance. It shows that the checks work on code yok has never seen. Two older open models could not do this upgrade by themselves. Qwen3.6 35B was stopped after 60 steps and almost three hours, gpt-oss 20B after four hours, and neither had code that compiled.

## Limits

- Code that a model opens is sent to the model provider. Files such as `.env` and `*.pem` are never copied in, but a password written in another file would be.
- An upgrade needs a site that runs on Linux, with SQL Server as the only service it depends on. .NET Framework is not supported.
- The comparison covers status, redirects, headers, cookies, content and saved data. It does not cover speed or what JavaScript does in the browser.
- Both versions run on Linux. On a Windows server .NET also changes where it takes its [language data](https://learn.microsoft.com/dotnet/core/compatibility/globalization/5.0/icu-globalization-api) from, so check sorting and date formats there yourself.
- Upgrades from .NET Core 3.0 and .NET 5 to 9 are accepted too, but only 3.1 has been tried.
- If the existing tests already fail, yok says so, because it can no longer tell whether a fix broke something else.
- Tests and a reviewer catch a lot, not everything. Read the patch before you apply or merge it.

## Tests

```
uv run pytest -n 4
```

Tests that need containers are skipped when Docker is not running. Set `YOK_ONLINE=1` to include the ones that download packages and open SQL Server, which means you accept its terms.

Every push to `main` runs them on Linux, and on Windows against a Docker daemon in WSL 2.
