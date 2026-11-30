# ouro

An AI agent that learns. After each task it saves what worked as a reusable **skill** or
**lesson**. The next time a similar task comes along, it starts from that skill, so it gets
faster and cheaper and makes fewer mistakes. It doesn't train a model. It keeps notes and
scripts in a git repo you can read and edit.

```bash
pip install -e .                       # Python 3.11+
export ANTHROPIC_API_KEY=sk-ant-...    # or `ant auth login`

ouro "rename the photos in ./trip by the date they were taken"
ouro good                              # it went well: trust what it learned
ouro wrong "keep the original files"   # it went wrong: this becomes a rule
ouro learned                           # what it knows now
```

## How it learns

1. **Do.** It does the task with file, shell and web tools, starting from any matching skill.
2. **Check.** A check that ran is the strongest evidence. Pass one with `--check "pytest -q"`.
   Your `good` or `wrong` comes next. Its own judgement counts least.
3. **Save.** A short call to Claude Haiku turns the run into a general, parameterized skill
   (a standard `SKILL.md`, plus scripts if they help) and up to three one-line lessons.
4. **Reuse.** Every task starts with the names and descriptions of its skills, and it loads
   the full text of the ones it needs.

Trust follows evidence:

| Evidence | What gets saved |
| --- | --- |
| The check passed, or you said `ouro good` | Trusted skill and lessons |
| No check, no feedback yet | Draft skill (listed, marked draft); draft lessons (not used yet) |
| The check failed | No skill; draft lessons only |
| The run read the web (`fetch_url`) | Marked untrusted and hidden until you `ouro approve` it |

A draft skill becomes trusted the first time it helps a later task that passes its check.

## The brain

Everything lives in `~/.ouro` (or `$OURO_HOME`), and every change is a git commit:

```
skills/<name>/SKILL.md     recipe in the standard SKILL.md format (Claude Code can read it too)
skills/<name>/*.py         optional scripts the skill uses
lessons/<id>.md            one-line pitfalls and facts
preferences/<id>.md        your rules
runs/<id>.json             redacted log of every task (not committed)
```

Secrets are redacted from run logs and from anything saved. The shell tool runs without
environment variables that look like credentials, and file tools only reach the working folder.

## Commands

| Command | What it does |
| --- | --- |
| `ouro "task"` / `ouro run "task"` | Do a task, then learn from it. `--check CMD`, `--dir PATH`, `--yes`, `--no-learn` |
| `ouro good [RUN]` | The last task (or RUN) went well: trust it, and learn from it if nothing was saved |
| `ouro wrong ["what to do instead"]` | Send that run's skills back to draft; your words become a rule |
| `ouro teach "always ..."` | Add a rule directly |
| `ouro learned` | List skills, preferences and lessons with their status |
| `ouro show ID` / `approve ID` / `forget ID` | Read, trust, or remove one item |
| `ouro last` | Summary of the last run |
| `ouro bench` | Prove learning: each demo task twice, with a fresh brain |

## Settings

Defaults work as they are. Override them in `~/.ouro/config.yaml`:

```yaml
task_model: claude-sonnet-5-5   # does the tasks
learn_model: claude-haiku-5-5   # writes skills and lessons
task_effort: medium
max_turns: 30
max_usd_per_task: 1.00
permissions:                    # allow | ask | deny
  run_shell: allow
  write_file: allow
```

By default, reading is allowed, and writing, the shell and the web ask first.

## Proving it learns: `ouro bench`

`benchmarks/tasks/` holds five demo tasks. Each has two versions with different inputs and a
hidden check script that the agent never sees:

| Task | What it does |
| --- | --- |
| rename-photos | Rename photos by date taken, from a metadata CSV |
| csv-summary | Total a CSV by a column into a sorted CSV |
| fix-failing-test | Find and fix the bug behind failing unit tests |
| page-notes | Turn a saved web page into Markdown notes with its links |
| changelog | Write a changelog from conventional-commit history |

`ouro bench` runs version 1, learns, then runs version 2 with a fresh brain, and reports
passes, skill reuse, turns and cost for each. It costs real API money (an estimated $1 or so with the
default models) and never touches your own brain.

## Development

```bash
python -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
pytest
```

The tests run offline with a scripted fake client.

## Roadmap

1. ✅ Agent, learning loop, skills, lessons, feedback, `ouro bench` (this release)
2. Trust and the nightly check: replay in Docker, merge, shelf, pin, backup, `why`, `undo`, `rollback`, `bisect`
3. Viewer (`ouro serve`), `ouro import` from your history, `ouro mcp` to share the brain with other agents
4. Practice mode, self-improving prompts and tools, skill packs
