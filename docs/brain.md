# The brain

Everything ouro knows lives in one folder, `~/.ouro` by default (set `OURO_HOME` or
`--home` to use another). It's plain files in a git repository: you can read them, edit them
in any editor, and undo anything.

```
~/.ouro/
  skills/<name>/SKILL.md     a recipe in the standard SKILL.md format
  skills/<name>/*.py ...     optional scripts and files the recipe uses
  lessons/l-<slug>.md        one-line facts and pitfalls
  preferences/p-<slug>.md    your rules
  runs/<run-id>.json         a redacted log of every task          (not in git)
  config.yaml                your settings                          (not in git)
  .git/                      the history of every change
```

## Every change is a commit

After each run and each command that changes something (`good`, `wrong`, `teach`, `approve`,
`forget`), ouro commits the brain with a message like `run 20261130-150412-a1b2: learned
csv-group-totals`. That gives you a full history for free:

```bash
cd ~/.ouro
git log --oneline                         # what was learned, and when
git show HEAD                             # exactly what the last run changed
git log -p -- skills/csv-group-totals     # every version of one skill
```

## Undo

The easy way: `ouro undo` reverses the last change, and each further `ouro undo` goes one
step back (see [Commands](commands.md#ouro-undo)).

For anything more specific, use git directly:

```bash
cd ~/.ouro
git revert HEAD                           # undo the last change, keeping history
git checkout HEAD~3 -- skills/csv-group-totals   # bring back an older version of one skill
git checkout <commit> -- lessons/l-some-lesson.md  # restore something you forgot
git commit -m "restore ..."
```

## Edit by hand

Each file is YAML frontmatter plus Markdown. Change the text, fix a step, or change a field,
and the next task uses it. Useful fields in a skill's `metadata:` block:

| Field | Meaning |
| --- | --- |
| `ouro_status` | `trusted` or `draft` |
| `ouro_untrusted` | `true` hides it from the agent until approved |
| `ouro_scope` | `global`, or a folder path to offer it only for tasks in that folder |
| `ouro_uses`, `ouro_wins`, `ouro_losses` | how often it was used and how that went |
| `ouro_version` | bumped every time the learning model updates it |
| `ouro_learned_by` | the model that wrote the current version |
| `ouro_source_run` | the run that last created or updated it |

Lessons and preferences have `id`, `kind`, `status`, `untrusted`, `source_run` and `created`,
then the text.

You can also write a skill yourself: create `skills/my-skill/SKILL.md` with `name`,
`description` (start it with "Use when ...") and the recipe. Without metadata it starts as a
draft; run `ouro approve my-skill` to trust it. You don't need to commit your edits: ouro
saves them to the history the next time it changes anything (or commit them yourself with
`git commit -am "..."` to give them their own entry).

## Run logs

`runs/<id>.json` records each task: the task, folder, model, status, turns, cost, skills
used, every tool call (shortened to 1,500 characters), the check result, what was learned
and your feedback. Secrets are redacted before saving. Run logs stay out of git, so they
never end up in a backup. Delete old ones whenever you like; `ouro good` and `ouro wrong`
need the run's log to work on it.

## Back up or move it

The brain is a normal git repo, so you can push it to a **private** remote:

```bash
cd ~/.ouro
git remote add origin git@github.com:<you>/ouro-brain.git
git push -u origin HEAD
```

On another computer, clone it to `~/.ouro`. Keep that repository private: skills can
contain details of your work.

## Share skills with other tools

Skills follow the standard `SKILL.md` format, so you can copy a folder from
`~/.ouro/skills/` into another agent's skills folder (for example `~/.claude/skills/`).
ouro's bookkeeping sits under `metadata:` and other tools ignore it.
