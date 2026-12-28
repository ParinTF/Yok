# yok

[ภาษาไทย](README.th.md)

[![test](https://github.com/ParinTF/Yok/actions/workflows/test.yml/badge.svg)](https://github.com/ParinTF/Yok/actions/workflows/test.yml)

AI agents that have to prove their work. yok does two jobs:

- **Fix a bug.** Describe it in plain words. An agent writes a test that fails because of the bug, and others race to make it pass.
- **Upgrade a .NET site.** yok records what the site answers on .NET Core 3.1 and what it saves in SQL Server. Agents then move the code to .NET 10 until both are the same.

Several agents can race, another one tries to break what they made, and you get the smallest change that survives. Your files are not touched until you say so.

![An upgrade in the yok web page: the new version builds, but four of eleven pages show a different year](docs/upgrade.png)

This is the upgrade demo after the first build that passed. Changing two version numbers was enough for the compiler, but on a site in Thai the date field went from the Buddhist year 2570 to 2027, without any error. The agent has to put that back before its work counts.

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

**With an open model on your own machine.** No key, and no code leaves the machine. Start a server that speaks the OpenAI API, such as [llama.cpp](https://github.com/ggml-org/llama.cpp). This model runs without a graphics card on a machine with 16 GB of memory:

```
llama-server -hf unsloth/Qwen3.6-35B-A3B-GGUF:UD-IQ3_XXS --no-mmproj --jinja --port 8080 -c 40960 -n 6000 --reasoning-budget 2048
```

In the commands below, leave out `--env-file .env` and add `--base-url http://localhost:8080/v1 --model qwen3.6`. [How good is it](#how-good-is-it) shows what to expect.

### Fix a bug

yok shows you the test it wrote and waits for you to agree before anything gets fixed.

```
cp -r examples/buggy-shop my-shop
uv run --env-file .env yok fix my-shop "Buying exactly 10 items gives no discount" --critic
uv run yok apply
```

With `--critic` another agent looks for mistakes before you see the result. It takes longer, and it is [worth the wait](#how-good-is-it).

![A finished bug fix in the yok web page](docs/demo.png)

This is the demo of the same bug. The first fixer (pink) passed every test with a sloppy change. The reviewer then showed that 9 items had started getting the discount too, and sent it back (red cross). The second fixer (yellow) won with a two-line change.

The first time it sees a repository, yok installs what the tests need, based on `requirements.txt`, `pyproject.toml` or `.csproj` files, and keeps the result as an image. For other languages, pass `--image` and `--setup`.

### Upgrade a site

```
uv run --env-file .env yok upgrade path/to/repo --beast
uv run yok apply
```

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

### For both

| To | Add |
|---|---|
| Have another agent review the work | `--critic` |
| Race three agents | `--racers 3` |
| Do both | `--beast` |
| Watch it live in the browser | `--web` |
| Race different models | `--racers 2 --model claude-sonnet-5-6 --model claude-opus-5-6` |
| Use a model you host yourself | `--base-url http://localhost:8080/v1 --model qwen3.6` |

## Give it a bug from your phone

[Open an issue with the yok form](https://github.com/ParinTF/Yok/issues/new?template=yok.yml), or put the label `yok` on any issue. A [workflow](.github/workflows/issue.yml) then does the work on GitHub's machines. It answers in the issue with what it changed, the evidence, a link to review and a replay of every step that opens on the phone.

It uses the secret `ANTHROPIC_API_KEY` if there is one. Without it, the open model from above runs on the CPU of the runner, which is free for public repositories. That takes about half an hour for a small bug and up to a few hours for a hard one. Only the owner can start it with the form, and only people with rights in the repository can add a label.

For your own repository, add this as `.github/workflows/yok.yml` and create a label named `yok`:

```yaml
name: yok
on:
  issues:
    types: [labeled]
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

The folder [`exam`](exam) has 17 tasks with known answers: bugs in Python and C#, and two .NET upgrades, one with SQL Server. Results are marked with tests that neither the agents nor yok get to see. Two open models did every task twice, on GitHub's free machines, which have no graphics card. This is how many they got right:

| | 11 tasks used while building yok | 6 harder tasks written afterwards | Minutes per task |
|---|---|---|---|
| Qwen3.6 35B, alone | 14 of 22 | 3 of 12 | 33 |
| Qwen3.6 35B, with `--critic` | 21 of 22 | 4 of 11 | 76 |
| gpt-oss 20B, alone | 15 of 22 | 1 of 12 | 21 |
| gpt-oss 20B, with `--critic` | 18 of 22 | 6 of 12 | 53 |

One of the runs in the second row had not finished after four hours and counts as not right. Another is missing, because Docker Hub was down when it started.

The second column is the fairer one. The instructions for the agents were improved while watching the first set, and no result of the second set was seen before these numbers. In each of those six the same mistake also shows up somewhere the report does not mention, but the documentation gives it away.

Nearly everything else was a wrong answer that yok let through, because no test it had could tell. So read what was changed before you use it, above all with a small model.

![A real run played back in ten seconds: the reviewer sends the fix back twice before it is accepted](docs/review.gif)

This is one of the runs with a reviewer. A new cart shows the items of the previous customer. The first fix solves that, but adding to a cart still changes the list it was loaded from. After the second fix it still changes the items in that list. The reviewer proves both with a test.

To measure another model, run `uv run yok exam --critic` with the options for that model, or start the `exam` workflow in the Actions tab. Claude has not been measured yet, because that needs an API key.

## How it works

```mermaid
flowchart LR
  bug([Bug report]) --> tester[Test writer]
  tester -->|failing test| you{You agree?}
  you -->|change it| tester
  you -->|yes| fixers[Fixers, one container each]
  old([Old site, running]) -->|its answers| fixers
  fixers -->|the test itself is wrong| tester
  fixers -->|passes in a clean copy| critic[Reviewer]
  critic -->|a case that is still wrong| fixers
  critic -->|nothing found| judge[Judge]
  judge --> patch([Patch or pull request])
```

Every agent is the same small loop in [`loop.py`](src/yok/loop.py) with different instructions: ask the model, run the one bash block it sends, return the output, repeat. What counts as done is ordinary code, in [`bugs.py`](src/yok/bugs.py) and [`upgrade.py`](src/yok/upgrade.py). So is the judge.

## Decisions worth explaining

**"Done" is a claim, not a result.** When a model says it is finished, its patch goes into a new container built from the original repository and is checked there. Anything it installed or changed in its own container cannot help it pass.

**A test has to fail first.** A test from the test writer or the reviewer only counts if it fails in a clean copy, in a new file, for a command that actually runs. Otherwise it is sent back with the reason. Changes a fixer makes to test files are dropped.

**The old site is the answer key.** Nobody has to write down what each page should say. yok opens the old version twice, at different times of the same day. Whatever differs between the two, such as clocks and random tokens, is left out. Everything else has to match, including the rows saved in the database.

**The reviewer needs evidence too.** For a bug it has to bring a test that fails. For an upgrade it has to name a request, which yok sends to both versions. In the demo it reads the code and finds an API that yok had not found by itself.

**The reviewer can be wrong.** A fixer may argue that something should stay different. That does not block the work, but it is listed in the report for a person to settle. A page that crashes cannot be argued away.

**So can the test.** Small models sometimes write a test that asks for the wrong thing, and a fixer that has to pass it then breaks correct code. If a fixer objects, the test writer looks again. A corrected test still has to fail on the old code, and the report says that it was changed and why.

**Every reviewer's case is used on every fixer.** Before choosing a winner, the judge runs all the cases found in the race against all the results. The smallest patch in the upgrade demo loses this way.

**One tool, plain text.** Models reply with a bash block instead of using a tool-calling API. That keeps small self-hosted models usable.

**Limits on damage.** Containers have no network, no extra privileges, and limits on memory, processes and time. During an upgrade they can reach NuGet and the package sources the repository already names, through a gate that refuses everything else. Text from GitHub issues can come from anyone, so those jobs may not touch `.github/`, where a new workflow would run as soon as it was pushed.

**Limits on cost.** Each agent stops after 30 steps, and a job stops at 500,000 tokens per racer.

## Tried on a real site

[Miniblog.Core](https://github.com/madskristensen/Miniblog.Core) at `b911eea`, logged in, 44 requests. The first version that compiled crashed on 33 of them: one package called code that .NET 10 no longer has, and another needed a library that used to come along by itself. In the end 34 answers were identical. The other 10 were left for a person, all for the same reason: the old HTML minifier garbles the `+` in a share link and the new one does not. Along the way the reviewer asked both versions for `/serviceworker` and caught a package update that had changed it.

As in the demos, the agents' replies in that run were written in advance. It shows that the checks work on code yok has never seen. The two open models from above could not do this upgrade by themselves. Qwen was stopped after 60 steps and almost three hours, gpt-oss after four hours, and neither had code that compiled.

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
uv run pytest
```

Tests that need containers are skipped when Docker is not running. Set `YOK_ONLINE=1` to include the ones that download packages and open SQL Server, which means you accept its terms.

Every push to `main` runs them on Linux, and on Windows against a Docker daemon in WSL 2.
