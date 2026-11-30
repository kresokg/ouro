# Troubleshooting

## Setup

**`error: externally-managed-environment` when running `pip install`**
Use a virtual environment: `python3 -m venv .venv && . .venv/bin/activate`, then install.

**`ensurepip is not available` when creating the venv**
Install the venv package: `sudo apt install python3-venv` (or `python3.X-venv` for your version).

**`ouro: command not found`**
Activate the venv (`. .venv/bin/activate`) in the folder where you installed ouro.

## Models

**`Not signed in to the Claude API`**
Set `ANTHROPIC_API_KEY` in this terminal, or run `ant auth login`.

**`openai: set OPENAI_API_KEY to use openai/...`** (or another provider)
Export that environment variable. Keys are never read from config files.

**`'xyz': add a provider prefix`**
Model names other than Claude need a provider: `openai/xyz`, `ollama/xyz`, ...

**`unknown provider 'name'`**
Use a built-in provider or add it under `providers:` with a `base_url`.

**`Can't reach http://localhost:11434/v1 ... Is ollama running?`**
Start Ollama (`ollama serve`) or LM Studio's server, or fix `base_url`.

**`... doesn't support tool calls`**
Pick a model with tool calling. For Ollama, models with the "tools" tag on ollama.com.

**The model loops, calls tools with broken arguments, or gives up**
The model is probably too small for agent work. Try a bigger one, or a cloud model.

**`near Ollama's context window`**
Raise `ollama_num_ctx` (needs more memory), or start Ollama with `OLLAMA_CONTEXT_LENGTH`.
Shorter tasks help too.

**`cost unknown` / `doesn't know the price`**
Add the model under `prices:` in config.yaml, or ignore it: only `max_turns` limits the run.

**`rate limit`**
Wait a minute and try again, or use a smaller model.

## Tasks

**The status is `budget_turns` or `budget_usd`**
The task hit a limit. Raise `max_turns` or `max_usd_per_task`, or split the task.

**Writing files or running commands says `[not allowed]` without asking**
You're running without a terminal (in a script), so ouro can't ask and refuses. Pass `--yes`,
or allow the tools you need in `permissions:`.

**`... is outside the working folder`**
File tools only reach the working folder. Run from the right folder or pass `--dir`.

**Learning skipped: ...**
The task itself finished, but the learning model failed (shown after the run). The run is
still saved, so you can try `ouro good` later.

## Learning

**It learned something wrong**
`ouro wrong "what to do instead"` sends it back to draft and adds your rule. To remove it
completely: `ouro forget <id>`. To undo everything the last run learned: `ouro undo`.

**`Can't undo: ... changed again later`**
A newer change touched the same file. Run `ouro undo` for the newer changes first, or use
git in `~/.ouro` (see [The brain](brain.md)).

**It doesn't reuse a skill**
Check `ouro learned`: is the skill untrusted (needs `ouro approve`), or scoped to another
folder? Is its description clear about when to use it? You can edit the description in
`~/.ouro/skills/<name>/SKILL.md`.

**It learned nothing**
Learning only keeps reusable procedures. One-off questions or trivial tasks save nothing,
which is expected. Failed runs (check failed, error) don't save skills.

**`unknown settings [...]` in config.yaml**
A setting name is misspelled. See [Settings](configuration.md) for the exact names.
