# Proving it learns: `ouro bench`

"It learns" is a claim, so ouro comes with a way to measure it.

## What it does

`benchmarks/tasks/` holds five demo tasks. Each has **two versions**: the same kind of job
with different files, names and details, so copying the first answer doesn't work. A hidden
check script, never copied into the agent's folder, decides whether each run really succeeded.

| Task | What it does |
| --- | --- |
| rename-photos | Rename photos by date taken, from a metadata CSV |
| csv-summary | Total a CSV by a column into a sorted CSV |
| fix-failing-test | Find and fix the bug behind failing unit tests (without changing the tests) |
| page-notes | Turn a saved web page into Markdown notes with its links |
| changelog | Write a changelog from conventional-commit history |

For each task, with a fresh, empty brain:

1. **Run 1** does version 1, then learns from it.
2. **Run 2 (learned)** does version 2 with what it learned.
3. **Run 2 (empty brain)** does version 2 again with a separate empty brain and no learning.
   This is the control.

Comparing run 2 with run 1 alone isn't fair: version 2 might simply be easier. Comparing run 2
*learned* with run 2 *empty brain* is the same task with and without learning, so the
difference is what learning bought you.

All tools are allowed during the bench, because it only touches throwaway folders in a temp
directory. Your own brain (`~/.ouro`) is never touched.

## Run it

```bash
ouro bench                                   # default models, all tasks
ouro bench --only csv-summary changelog      # a few tasks
ouro bench --model ollama/qwen3:8b           # test a local model (free, slow)
ouro bench --model claude-haiku-5-5 --no-control   # cheapest Claude run
```

With the default Claude models a full run costs an estimated $1 to $2; `--no-control` saves
about a third.

## Read the report

```
ouro bench  model claude-sonnet-5-5, learning claude-haiku-5-5

task                         run 1     run 2 (learned)   run 2 (empty brain)  skill used on run 2
csv-summary             pass  6t $0.041     pass  3t $0.018      pass  6t $0.039  csv-group-totals
...

passed:      run 1 5/5, run 2 5/5, empty brain 4/5
skill reuse: 4/5 second runs loaded a learned skill
turns:       31 -> 17 (-45%)
task cost:   $0.210 -> $0.104 (-50%)
learning:    $0.006 in total
vs empty brain on the same tasks: turns 30 -> 17 (-43%), cost $0.200 -> $0.104 (-48%)
```

(Illustrative numbers.) What to look for:

- **skill reuse:** run 2 loaded the skill learned in run 1. If this is 0, the skills aren't
  general enough or their descriptions don't match.
- **vs empty brain:** fewer turns, lower cost or more passes than the control. This is the
  headline number.
- **passed:** learning should never make results worse.

Full results, including every run's status and what was learned, are saved as JSON in
`bench-results/`. Use `--keep` to keep the temporary brain and folders and look at the
skills it wrote.

Models are not deterministic. One bench run is a good sign, not a proof; run it a few
times before drawing firm conclusions.

## Add your own task

Create a folder in `benchmarks/tasks/` (or your own folder, passed with `--tasks-dir`):

```
my-task/
  task.yaml
  check.py
  a/        starting files for version 1
  b/        starting files for version 2
```

`task.yaml`:

```yaml
name: my-task
description: One line about the kind of job.
runs:
  - files: a
    prompt: >-
      The task as a user would ask it, version 1.
  - files: b
    prompt: >-
      The same kind of task with different names and details, version 2.
```

`check.py` runs with the agent's folder as the current directory and gets the version
(`a` or `b`) as its first argument. It exits 0 on success, or exits with a message on failure.
Read expected inputs from `Path(__file__).parent / version` so the agent can't see the answers.

If a version needs setup that can't be stored as plain files (a git repository, for
example), add `_setup.py` to its folder: it runs in the fresh folder and is then deleted.
See `changelog/` for an example.

Good bench tasks are realistic, take a few steps, and have a check that can't be passed
by accident (verify the actual content, not just that a file exists).
