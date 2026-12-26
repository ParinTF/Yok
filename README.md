# yok

[ภาษาไทย](README.th.md)

[![test](https://github.com/ParinTF/Yok/actions/workflows/test.yml/badge.svg)](https://github.com/ParinTF/Yok/actions/workflows/test.yml)

Describe a bug in plain words. yok writes a test that proves the bug is real, sends several AI agents to fix it in separate containers, has another agent try to break each fix, and gives you the smallest one that survives. Your files are not touched until you say so.

![A finished job in the yok web page](docs/demo.png)

The bug in this picture is "buying exactly 10 items gives no discount". The first fixer (pink) passed every test with a sloppy change. The reviewer then showed that 9 items had started getting the discount too, and sent it back (red cross). The second fixer (yellow) won with a two-line change.

The name comes from ยกเครื่อง, Thai for overhauling an engine. The interface is in Thai.

## Try it without an API key

You need [Docker Desktop](https://www.docker.com/products/docker-desktop/) running and [uv](https://docs.astral.sh/uv/).

```
git clone https://github.com/ParinTF/Yok
cd Yok
uv sync
uv run yok demo --web
```

The model's answers in the demo are written in advance. Every command and every test runs for real in Docker.

## Use it with a real model

Put a key from [platform.claude.com](https://platform.claude.com) in a file named `.env`:

```
ANTHROPIC_API_KEY=your-key
```

Then describe the bug. yok shows you the test it wrote and waits for you to agree before anything gets fixed.

```
cp -r examples/buggy-shop my-shop
uv run --env-file .env yok fix my-shop "Buying exactly 10 items gives no discount"
uv run yok apply
```

| To | Add to `fix` |
|---|---|
| Have another agent review the fix | `--critic` |
| Race three agents | `--racers 3` |
| Do both | `--beast` |
| Watch it live in the browser | `--web` |
| Race different models | `--racers 2 --model claude-sonnet-5-6 --model claude-opus-5-6` |
| Use a model you host yourself | `--base-url http://localhost:8080/v1 --model qwen3-14b` |

The first time it sees a repository, yok installs what the tests need, based on `requirements.txt`, `pyproject.toml` or `.csproj` files, and keeps the result as an image. For other languages, pass `--image` and `--setup`.

## Take work from GitHub

With [gh](https://cli.github.com) logged in, `yok issue owner/repo#12` fixes one issue and opens a pull request with the evidence. `yok watch owner/repo` keeps doing that for every open issue labelled `yok`.

## How it works

```mermaid
flowchart LR
  bug([Bug report]) --> tester[Test writer]
  tester -->|failing test| you{You agree?}
  you -->|change it| tester
  you -->|yes| fixers[Fixers, one container each]
  fixers -->|passes in a clean copy| critic[Reviewer]
  critic -->|test that still fails| fixers
  critic -->|nothing found| judge[Judge]
  judge --> patch([Patch or pull request])
```

The test writer, fixers and reviewer are the same small loop in [`loop.py`](src/yok/loop.py) with different instructions: ask the model, run the one bash block it sends, return the output, repeat. The judge is ordinary code.

## Decisions worth explaining

**"Done" is a claim, not a result.** When a model says it is finished, its patch goes into a new container built from the original repository and the tests run there. Anything it installed or changed in its own container cannot help it pass.

**A test has to fail first.** A test from the test writer or the reviewer only counts if it fails in a clean copy, in a new file, for a command that actually runs. Otherwise it is sent back with the reason.

**Editing the tests does not count.** Changes a fixer makes to test files are dropped before the check and recorded in the summary.

**The reviewer can be wrong.** A fixer may fix the case or dispute it. Disputes do not block the fix. They are listed in the report for a person to settle.

**Every reviewer's case is used on every fixer.** Before choosing a winner, the judge runs all the cases found in the race against all the fixes, so a weakness found in one lane counts against the others too.

**One tool, plain text.** Models reply with a bash block instead of using a tool-calling API. That keeps small self-hosted models usable.

**Limits on damage.** Containers have no network, no extra privileges, and limits on memory, processes and time. Text from GitHub issues can come from anyone, so those jobs may not touch `.github/`, where a new workflow would run as soon as it was pushed.

**Limits on cost.** Each agent stops after 30 steps, and a job stops at 500,000 tokens per racer.

## Limits

- Code that a model opens is sent to the model provider. Files such as `.env` and `*.pem` are never copied in, but a password written in another file would be.
- If the existing tests already fail, yok says so, because it can no longer tell whether a fix broke something else.
- Tests and a reviewer catch a lot, not everything. Read the patch before you apply or merge it.

## Tests

```
uv run pytest
```

Tests that need containers are skipped when Docker is not running. Set `YOK_ONLINE=1` to include the ones that download packages.

Every push to `main` runs them on Linux, and on Windows against a Docker daemon in WSL 2.
