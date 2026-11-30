# Commands

Every command accepts `--home PATH` (before the command) to use a different brain folder
than `~/.ouro` or `$OURO_HOME`. `ouro --version` prints the version.

## `ouro run` (or just `ouro "task"`)

Do a task, check it, learn from it, and commit the brain.

```bash
ouro "rename the photos in ./trip by date taken"
ouro run "rename the photos in ./trip by date taken"     # the same
```

| Flag | Meaning |
| --- | --- |
| `--check CMD` | A command that proves success (exit code 0), run in the working folder after the task. Makes what is learned trusted when it passes. |
| `--dir PATH` | Working folder. Default: the current folder. File tools can't leave it. |
| `--yes`, `-y` | Allow every tool for this run without asking. |
| `--no-learn` | Do the task but save nothing. |
| `--model M`, `-m M` | Model for this task, e.g. `ollama/qwen3:8b`. Overrides `task_model`. |
| `--learn-model M` | Model that writes skills and lessons. Overrides `learn_model`. |
| `--verbose`, `-v` | Also print the start of each tool's output. |

When asked to allow a tool: `y` allows it once, `a` allows that tool for the rest of the run,
anything else refuses (the agent is told and tries another way). Without a terminal (in a
script), tools that need asking are refused unless you pass `--yes`.

Exit codes: `0` done (and the check passed, if any), `1` error (for example no API key or the
model can't be reached), `2` finished but not successfully (check failed, budget hit, refused).

## `ouro good [RUN]`

The last run (or RUN) went well. Trusts everything it saved, credits the skills it used,
and if it saved no skill, runs the learning step again with your confirmation as evidence.

## `ouro wrong ["what to do instead"] [--run RUN]`

The last run (or RUN) went wrong. Its skills go back to draft and the skills it used get a
loss. Your words, if any, become a trusted preference.

## `ouro teach "rule"`

Add a preference directly, e.g. `ouro teach "write dates as YYYY-MM-DD"`. Duplicates are ignored.

## `ouro learned`

List all skills (with status, uses, wins, losses and description), preferences and lessons.

## `ouro show ID`

Print one skill's `SKILL.md` and list its files, or print one note. IDs are a skill's name
(`csv-group-totals`) or a note's id (`l-...` for lessons, `p-...` for preferences), as shown
by `ouro learned`.

## `ouro approve ID`

Trust a draft or untrusted item.

## `ouro forget ID`

Delete an item. It is still in the brain's git history if you need it back (see
[The brain](brain.md)).

## `ouro undo`

Reverse the last change to what ouro knows: a run's learning, `good`, `wrong`, `teach`,
`approve` or `forget`. Run it again to go one more step back.

```
$ ouro undo
Undid: run 20261130-150412-a1b2: learned csv-group-totals (2 files). Run `ouro undo` again to go further back.
```

- If you edited the brain by hand, ouro saves your edits first and never undoes them.
- If a change can't be reversed on its own (a file it touched changed again later, for
  example by your hand edit), ouro changes nothing and tells you.
- Undo only changes the brain. Files the agent created in your working folder stay as they are.
- Every undo is itself saved in the brain's history, so nothing is lost. To redo, use git:
  `cd ~/.ouro && git revert HEAD`.

## `ouro last`

Summary of the last run: status, turns, cost, model, skills used, check result, what was
learned, and your feedback.

## `ouro bench`

Measure learning on the demo tasks. See [Proving it learns](bench.md).

| Flag | Meaning |
| --- | --- |
| `--model M`, `-m M` | Model to test |
| `--learn-model M` | Learning model |
| `--only NAME ...` | Run only these tasks |
| `--no-control` | Skip the empty-brain control runs (cheaper, less proof) |
| `--keep` | Keep the temporary brain and folders, and print where they are |
| `--tasks-dir PATH` | Use your own task folder |
| `--out DIR` | Where to write the JSON results (default `bench-results`) |
| `--verbose`, `-v` | Show tool calls as they happen |

## `ouro init`

Create the brain folder now (it's also created on first use).
