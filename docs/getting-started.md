# Getting started

## What you need

- Python 3.11 or newer, and git.
- One model to talk to. Either:
  - a **Claude API key** (the default; `claude-sonnet-5-5` does the tasks and the much cheaper
    `claude-haiku-5-5` writes the skills), or
  - a key for another provider, or a **local model** with Ollama or LM Studio. See
    [Models and providers](models.md).

## Install

```bash
git clone https://github.com/kresokg/ouro.git
cd ouro
python3 -m venv .venv
. .venv/bin/activate
pip install -e .
ouro --version
```

On Ubuntu or Debian, if `python3 -m venv` fails with "ensurepip is not available", install
the venv package for your Python version first, for example `sudo apt install python3-venv`
(or `python3.14-venv`).

Install with `-e` (editable): `ouro bench` finds its demo tasks in the repo folder.

## Connect a model

Claude (default):

```bash
export ANTHROPIC_API_KEY=sk-ant-...     # or sign in once with `ant auth login`
```

Put the `export` line in `~/.bashrc` to keep it. Never paste keys into a chat, an issue or
a file inside a repo.

Anything else, for example a local model:

```bash
ollama pull qwen3:8b
ouro "list the five largest files here" --model ollama/qwen3:8b
```

## Your first task

```bash
mkdir -p ~/ouro-test && cd ~/ouro-test
printf 'region,amount\nnorth,10\nsouth,5\nnorth,2.5\n' > sales.csv
ouro "create summary.csv with the total amount per region, largest first"
```

What you will see:

1. The first time, ouro creates its brain in `~/.ouro`.
2. For each tool the agent wants to use, a line like `-> write_file {"path": "summary.csv", ...}`.
   Reading is allowed by default. Writing files, running shell commands and fetching web
   pages ask first: answer `y`, `n`, or `a` to allow that tool for the rest of the run.
   `--yes` allows everything for one run.
3. The agent's answer, then a summary line:

   ```
   [done in 3 turns, $0.0123 | skills used: none | learned: csv-group-totals | run 20261130-150412-a1b2]
   ```

4. Because no check ran, what it learned is saved as a **draft**, and it asks:
   `Tell me how it went: ouro good or ouro wrong "what to do instead"`.

## Tell it how it went

```bash
ouro good                                  # trusted: used freely from now on
ouro wrong "round totals to 2 decimals"    # skill back to draft, your words become a rule
```

Better still, give it a check when you start, so it doesn't need to ask:

```bash
ouro "fix the failing tests" --check "python -m pytest -q"
```

A check is any command that exits with 0 when the task succeeded. A passing check makes what
it learned trusted straight away; a failing one stops it from saving a skill.

## See what it learned

```bash
ouro learned                 # every skill, preference and lesson, with status and counts
ouro show csv-group-totals   # the full recipe
ouro last                    # the last run
```

Next: [How ouro learns](how-it-learns.md).
