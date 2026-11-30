# Settings

ouro works without any settings. To change something, create `~/.ouro/config.yaml` (or
`$OURO_HOME/config.yaml`). It is not committed to the brain's git history, so it is a safe
place for machine-specific values. Never put API keys in it: keys come from environment variables.

A misspelled setting is an error, so typos don't go unnoticed.

## All settings

```yaml
# Models (see models.md for every provider)
task_model: claude-sonnet-5-5   # does the tasks
task_effort: medium             # Claude only: low | medium | high
learn_model: claude-haiku-5-5   # writes skills and lessons; a cheap model is fine

# Budgets, per task
max_turns: 30                   # model calls per task
max_usd_per_task: 1.00          # stops the task when its cost reaches this
max_tokens_per_turn: 16000      # longest single reply
shell_timeout_s: 120            # a shell command is stopped after this many seconds

# What the agent may do without asking: allow | ask | deny
permissions:
  read_file: allow
  list_dir: allow
  load_skill: allow
  write_file: ask
  edit_file: ask
  run_shell: ask
  fetch_url: ask

# Other providers (optional)
providers: {}                   # your own OpenAI-compatible servers
prices: {}                      # $ per million tokens for models ouro has no price for
ollama_num_ctx: 32768           # context window asked of Ollama
```

## Models and effort

`task_model` is used for the work and `learn_model` for one short call after each task.
A strong task model and a cheap learning model is a good default. Any model name from
[Models and providers](models.md) works in either place. You can also override them for one
run with `--model` and `--learn-model`.

`task_effort` only applies to Claude. Higher effort thinks more and costs more. `medium`
suits most tasks.

## Budgets

A task stops at whichever comes first: `max_turns` model calls, or `max_usd_per_task`
dollars. The status then reads `budget_turns` or `budget_usd`. If ouro doesn't know a
model's price, it warns you once and only `max_turns` applies (add the price under `prices:`).

## Permissions

| Tool | What it does | Default |
| --- | --- | --- |
| `read_file` | Read a text file in the working folder | allow |
| `list_dir` | List a folder in the working folder | allow |
| `load_skill` | Read one of its own learned skills | allow |
| `write_file` | Create or overwrite a file in the working folder | ask |
| `edit_file` | Replace one exact piece of text in a file | ask |
| `run_shell` | Run a shell command in the working folder | ask |
| `fetch_url` | Download a web page or file | ask |

`deny` refuses without asking. Tools not listed default to `ask`. File tools are always
limited to the working folder, whatever you set here. `run_shell` is not: a shell command
can do anything your user account can, which is why it asks by default. See
[Safety and privacy](security.md).

A common setup for a trusted project folder:

```yaml
permissions:
  write_file: allow
  edit_file: allow
```

## Providers and prices

```yaml
providers:
  mybox:                                  # use as mybox/<model>
    base_url: "http://192.168.1.20:8000/v1"
    api_key_env: MYBOX_KEY                # name of the environment variable, not the key
    local: true                           # optional: costs $0, friendlier errors
  ollama:                                 # override a built-in provider's address
    base_url: "http://gpu-box:11434/v1"

prices:
  openai/<model>: [1.00, 4.00, 0.10]      # input, output, cached input, $ per million tokens
  mybox/llama: [0, 0]                     # two numbers: cached input costs the same as input
```

Copy real prices from the provider's price page; the numbers above are only examples. See
[Models and providers](models.md) for details.

## Environment variables

| Variable | Meaning |
| --- | --- |
| `OURO_HOME` | Brain folder (default `~/.ouro`) |
| `ANTHROPIC_API_KEY` | Claude key (or sign in with `ant auth login`) |
| `OPENAI_API_KEY`, `GEMINI_API_KEY`, `OPENROUTER_API_KEY`, `GROQ_API_KEY` | Keys for those providers |
| `OLLAMA_CONTEXT_LENGTH` | Set when starting Ollama, if it ignores `ollama_num_ctx` |
