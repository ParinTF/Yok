# yok

[ภาษาไทย](README.th.md)

[![test](https://github.com/ParinTF/Yok/actions/workflows/test.yml/badge.svg)](https://github.com/ParinTF/Yok/actions/workflows/test.yml)

AI agents that have to prove their work. yok does two jobs:

- **Fix a bug.** Describe it in plain words. An agent writes a test that fails because of the bug, and others race to make it pass.
- **Upgrade a .NET site.** yok records what the site answers on .NET Core 3.1. Agents then move the code to .NET 10 until every page answers the same.

Several agents can race, another one tries to break what they made, and you get the smallest change that survives. Your files are not touched until you say so.

![An upgrade in the yok web page: the new version builds, but four of eleven pages show a different year](docs/upgrade.png)

This is the upgrade demo after the first build that passed. Changing two version numbers was enough for the compiler, but on a site in Thai the date field went from the Buddhist year 2570 to 2027, without any error. The agent has to put that back before its work counts.

The name comes from ยกเครื่อง, Thai for overhauling an engine. The interface is in Thai.

## Try it without an API key

You need [Docker Desktop](https://www.docker.com/products/docker-desktop/) running and [uv](https://docs.astral.sh/uv/).

```
git clone https://github.com/ParinTF/Yok
cd Yok
uv sync
uv run yok demo --web
uv run yok demo upgrade --web
```

The model's answers in the demos are written in advance. Every command, test and page runs for real in Docker. The upgrade demo downloads both .NET SDKs the first time, about 600 MB.

## Use it with a real model

Put a key from [platform.claude.com](https://platform.claude.com) in a file named `.env`:

```
ANTHROPIC_API_KEY=your-key
```

### Fix a bug

yok shows you the test it wrote and waits for you to agree before anything gets fixed.

```
cp -r examples/buggy-shop my-shop
uv run --env-file .env yok fix my-shop "Buying exactly 10 items gives no discount"
uv run yok apply
```

![A finished bug fix in the yok web page](docs/demo.png)

This is the demo of the same bug. The first fixer (pink) passed every test with a sloppy change. The reviewer then showed that 9 items had started getting the discount too, and sent it back (red cross). The second fixer (yellow) won with a two-line change.

The first time it sees a repository, yok installs what the tests need, based on `requirements.txt`, `pyproject.toml` or `.csproj` files, and keeps the result as an image. For other languages, pass `--image` and `--setup`.

### Upgrade a site

```
uv run --env-file .env yok upgrade path/to/repo --beast
uv run yok apply
```

yok follows every link and sends every form it finds, empty and filled in. The repository does not need any tests. If it has some that pass on the old version, they have to pass on the new one too.

| To | Add to `upgrade` |
|---|---|
| Compare something no page links to | `--visit /api/orders/1` |
| Log in before looking around | `--visit "FORM /login User=demo&Password=demo"` |
| Give the site a setting it needs | `--env Name=value` |
| Pick one of several sites | `--project src/Shop/Shop.csproj` |

The model can read these values, so use test accounts only.

### For both

| To | Add |
|---|---|
| Have another agent review the work | `--critic` |
| Race three agents | `--racers 3` |
| Do both | `--beast` |
| Watch it live in the browser | `--web` |
| Race different models | `--racers 2 --model claude-sonnet-5-6 --model claude-opus-5-6` |
| Use a model you host yourself | `--base-url http://localhost:8080/v1 --model qwen3-14b` |

## Take work from GitHub

With [gh](https://cli.github.com) logged in, `yok issue owner/repo#12` fixes one issue and opens a pull request with the evidence. `yok watch owner/repo` keeps doing that for every open issue labelled `yok`.

## How it works

```mermaid
flowchart LR
  bug([Bug report]) --> tester[Test writer]
  tester -->|failing test| you{You agree?}
  you -->|change it| tester
  you -->|yes| fixers[Fixers, one container each]
  old([Old site, running]) -->|its answers| fixers
  fixers -->|passes in a clean copy| critic[Reviewer]
  critic -->|a case that is still wrong| fixers
  critic -->|nothing found| judge[Judge]
  judge --> patch([Patch or pull request])
```

Every agent is the same small loop in [`loop.py`](src/yok/loop.py) with different instructions: ask the model, run the one bash block it sends, return the output, repeat. What counts as done is ordinary code, in [`bugs.py`](src/yok/bugs.py) and [`upgrade.py`](src/yok/upgrade.py). So is the judge.

## Decisions worth explaining

**"Done" is a claim, not a result.** When a model says it is finished, its patch goes into a new container built from the original repository and is checked there. Anything it installed or changed in its own container cannot help it pass.

**A test has to fail first.** A test from the test writer or the reviewer only counts if it fails in a clean copy, in a new file, for a command that actually runs. Otherwise it is sent back with the reason. Changes a fixer makes to test files are dropped.

**The old site is the answer key.** Nobody has to write down what each page should say. yok opens the old version twice, at different times of the same day. Whatever differs between the two, such as clocks and random tokens, is left out. Everything else has to match.

**The reviewer needs evidence too.** For a bug it has to bring a test that fails. For an upgrade it has to name a request, which yok sends to both versions. In the demo it reads the code and finds an API that no page links to.

**The reviewer can be wrong.** A fixer may argue that something should stay different. That does not block the work, but it is listed in the report for a person to settle. A page that crashes cannot be argued away.

**Every reviewer's case is used on every fixer.** Before choosing a winner, the judge runs all the cases found in the race against all the results. The smallest patch in the upgrade demo loses this way.

**One tool, plain text.** Models reply with a bash block instead of using a tool-calling API. That keeps small self-hosted models usable.

**Limits on damage.** Containers have no network, no extra privileges, and limits on memory, processes and time. During an upgrade they can reach NuGet and the package sources the repository already names, through a gate that refuses everything else. Text from GitHub issues can come from anyone, so those jobs may not touch `.github/`, where a new workflow would run as soon as it was pushed.

**Limits on cost.** Each agent stops after 30 steps, and a job stops at 500,000 tokens per racer.

## Tried on a real site

[Miniblog.Core](https://github.com/madskristensen/Miniblog.Core) at `b911eea`, logged in, 35 requests. The first version that compiled crashed on 24 of them: one package called code that .NET 10 no longer has, and another needed a library that used to come along by itself. In the end 27 answers were identical. The other 8 were left for a person, because the old HTML minifier garbles the `+` in a share link and the new one does not. Along the way the reviewer asked both versions for `/serviceworker` and caught a package update that had changed it.

As in the demos, the agents' replies in that run were written in advance. It shows that the checks work on code yok has never seen, not how well a model does. That still has to be measured.

## Limits

- Code that a model opens is sent to the model provider. Files such as `.env` and `*.pem` are never copied in, but a password written in another file would be.
- An upgrade needs a site that runs on Linux without other services, so a site that needs SQL Server cannot be opened yet. .NET Framework is not supported.
- The comparison covers status, redirects, headers and content. It does not cover cookies, speed or what JavaScript does in the browser.
- Upgrades from .NET Core 3.0 and .NET 5 to 9 are accepted too, but only 3.1 has been tried.
- If the existing tests already fail, yok says so, because it can no longer tell whether a fix broke something else.
- Tests and a reviewer catch a lot, not everything. Read the patch before you apply or merge it.

## Tests

```
uv run pytest
```

Tests that need containers are skipped when Docker is not running. Set `YOK_ONLINE=1` to include the ones that download packages.

Every push to `main` runs them on Linux, and on Windows against a Docker daemon in WSL 2.
