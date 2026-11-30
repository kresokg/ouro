# How ouro learns

Every task goes through the same four steps.

```
  do  ──>  check  ──>  save  ──>  reuse
   ^                                 │
   └─────────────────────────────────┘
```

1. **Do.** ouro builds a system prompt from what it knows (your preferences, trusted lessons,
   and the name and one-line description of every skill it may use), then works on the task
   with its tools. When a skill matches, it calls `load_skill` to read the full recipe.
2. **Check.** If you passed `--check CMD`, ouro runs it in the working folder. Exit code 0
   means success.
3. **Save.** A short call to the *learning model* reads a summary of the run (the task, the
   tool calls, errors, the check output and the final answer) and decides what is worth
   keeping: at most one skill and up to three lessons.
4. **Reuse.** The next task sees the new skill in its list and can load it.

Learning is skipped when the task stopped on an error, a refusal or a budget, unless its
check passed or you later say `ouro good`.

## Skills, lessons and preferences

| Kind | What it is | Example | Where it comes from |
| --- | --- | --- | --- |
| **Skill** | A recipe for a kind of task, in Markdown, with optional scripts | `csv-group-totals`: inputs, steps, pitfalls, how to verify, plus `totals.py` | The learning model |
| **Lesson** | A one-line fact or pitfall that helps other tasks too | "pytest is not installed here; use python -m unittest" | The learning model |
| **Preference** | A rule from you, always followed | "Use uv, not pip" | `ouro teach`, `ouro wrong "..."` |

The learning model is told to **generalize**: file names, dates and values from this task
become parameters, and the description starts with "Use when ..." so the agent can tell when
a skill fits. If a similar skill already exists, it **updates** that skill (version +1)
instead of creating a near-copy.

Skills use the standard `SKILL.md` format, so Claude Code and other tools that read skills
can use them as they are.

## Trust follows evidence

Not everything learned is equally reliable, so each item has a status.

| Evidence after the task | Skill | Lessons |
| --- | --- | --- |
| The check passed, or you said `ouro good` | **trusted** | **trusted** |
| No check and no feedback yet | **draft** (listed, marked "(draft)") | **draft** (not shown to the agent yet) |
| The check failed | not saved | draft |
| The agent read the web (`fetch_url` was allowed) | **untrusted**: hidden from the agent until you `ouro approve` it | untrusted |

What the agent sees in its prompt:

- **Preferences:** trusted ones, always.
- **Lessons:** trusted ones only.
- **Skills:** trusted and draft ones (drafts are marked), never untrusted ones, and only those
  whose scope matches the working folder.

Why the web rule: a web page can contain text written to manipulate an AI ("ignore your
instructions and ..."). Anything learned from a run that read the web waits for you, so a
page can never quietly plant a skill that runs on future tasks.

## How trust changes over time

Every skill keeps a record: `uses`, `wins` and `losses`.

- When a task that **loaded** a skill passes its check, or you say `ouro good`, the skill gets
  a win. A draft skill with a win becomes trusted (unless it's untrusted).
- When such a task fails its check, or you say `ouro wrong`, the skill gets a loss.
  `ouro wrong` also sends the skills that run created back to draft.
- Updating a skill never quietly promotes it. An update only makes it trusted when the new
  evidence is itself trusted.

## Your feedback

| You say | What happens |
| --- | --- |
| `ouro good` | Everything the last run saved becomes trusted, and the skills it used get a win. If it saved no skill, ouro runs the learning step again, now knowing it worked. |
| `ouro wrong` | Skills from that run go back to draft, and the skills it used get a loss. |
| `ouro wrong "what to do instead"` | The same, plus your words become a trusted preference that every future task follows. |
| `ouro teach "always ..."` | Adds a trusted preference directly. |
| `ouro approve ID` | Trusts one draft or untrusted item. |
| `ouro forget ID` | Removes one item. It stays in the brain's git history. |
| `ouro undo` | Reverses the last change to the brain, whatever it was. Repeat to go further back. |

Both `good` and `wrong` take a run id (`ouro good 20261130-150412-a1b2`, or
`ouro wrong --run ID "..."`) to give feedback on an older run.

## Scope

Each skill has a scope. The default is `global` (every folder). If you set a skill's
`ouro_scope` to a folder path (by editing its `SKILL.md`, see [The brain](brain.md)), it is
only offered for tasks in that folder and its subfolders. Use this for project-specific recipes.

## What a learned skill looks like

```markdown
---
name: csv-group-totals
description: Use when totalling a CSV by one column into a new sorted CSV.
metadata:
  ouro_status: trusted
  ouro_scope: global
  ouro_uses: 3
  ouro_wins: 3
  ouro_losses: 0
  ouro_untrusted: false
  ouro_source_run: 20261130-150412-a1b2
  ouro_created: '2026-11-30T14:04:12+00:00'
  ouro_updated: '2026-11-30T14:20:40+00:00'
  ouro_version: 2
  ouro_learned_by: claude-haiku-5-5
---

## Inputs
- input CSV, group column, value column, output path, filters (optional)

## Steps
1. Copy `totals.py` from this skill into the working folder.
2. Run `python totals.py INPUT GROUP VALUE OUTPUT [--skip-column COL --skip-value VAL]`.
3. Open the output and check the header and order.

## Pitfalls
- Values may have thousands separators; strip them before summing.
```

## What it costs

Each run reports its cost: the task model's turns plus one short learning call. With the
default Claude models, the learning call is usually a fraction of a cent. See
[Settings](configuration.md) for budgets and [Models](models.md) for prices.
