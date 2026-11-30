# ouro

An AI agent that learns. After each task it saves what worked as a reusable **skill** or
**lesson**. The next time a similar task comes along, it starts from that skill, so it gets
faster and cheaper and makes fewer mistakes. It doesn't train a model. It keeps notes and
scripts in a git repo you can read and edit, so what it learns works with any model.

```bash
pip install -e .                       # Python 3.11+
export ANTHROPIC_API_KEY=sk-ant-...    # or `ant auth login`, or use another provider (below)

ouro "rename the photos in ./trip by the date they were taken"
ouro good                              # it went well: trust what it learned
ouro wrong "keep the original files"   # it went wrong: this becomes a rule
ouro learned                           # what it knows now
```

**Documentation:** [docs/](docs/README.md): getting started, how it learns, every command
and setting, models and local setup, the brain, safety, the benchmark, architecture and
troubleshooting.

## How it learns

1. **Do.** It does the task with file, shell and web tools, starting from any matching skill.
2. **Check.** A check that ran is the strongest evidence. Pass one with `--check "pytest -q"`.
   Your `good` or `wrong` comes next. Its own judgement counts least.
3. **Save.** A short call to the learning model (Claude Haiku by default) turns the run into a general, parameterized skill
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
Shell commands are not sandboxed: they ask first by default, and for full isolation you can
run ouro in a container or other sandbox ([how](docs/security.md#full-isolation-run-ouro-in-a-sandbox)).

## Commands

| Command | What it does |
| --- | --- |
| `ouro "task"` / `ouro run "task"` | Do a task, then learn from it. `--check CMD`, `--dir PATH`, `--yes`, `--no-learn`, `--model M`, `--learn-model M` |
| `ouro good [RUN]` | The last task (or RUN) went well: trust it, and learn from it if nothing was saved |
| `ouro wrong ["what to do instead"]` | Send that run's skills back to draft; your words become a rule |
| `ouro teach "always ..."` | Add a rule directly |
| `ouro learned` | List skills, preferences and lessons with their status |
| `ouro show ID` / `approve ID` / `forget ID` | Read, trust, or remove one item |
| `ouro undo` | Reverse the last change to what it knows; repeat to go further back |
| `ouro last` | Summary of the last run |
| `ouro bench` | Prove learning: each demo task twice with a fresh brain, plus an empty-brain control. `--model M`, `--no-control` |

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

## Any model

ouro talks to Claude natively and to everything else through the OpenAI-compatible API, with
no extra packages. Name a model with its provider in front:

| Model name | Provider | Key |
| --- | --- | --- |
| `claude-sonnet-5-5` | Anthropic (default; prompt caching, adaptive thinking, fallbacks) | `ANTHROPIC_API_KEY` |
| `openai/<model>` | OpenAI | `OPENAI_API_KEY` |
| `gemini/<model>` | Google Gemini | `GEMINI_API_KEY` |
| `openrouter/<vendor>/<model>` | OpenRouter (hundreds of models) | `OPENROUTER_API_KEY` |
| `groq/<model>` | Groq | `GROQ_API_KEY` |
| `ollama/<model>` | Ollama on this machine, free | none |
| `lmstudio/<model>` | LM Studio on this machine, free | none |
| `<name>/<model>` | Any OpenAI-compatible server you add | you choose |

```bash
ouro "summarize notes.txt" --model ollama/qwen3:8b
ouro bench --model openai/<model> --learn-model claude-haiku-5-5
```

Or set it for good in `config.yaml`:

```yaml
task_model: ollama/qwen3:8b
learn_model: ollama/qwen3:8b
ollama_num_ctx: 32768           # context window asked of Ollama
providers:                      # your own servers, or a new address for a built-in one
  mybox: {base_url: "http://192.168.1.20:8000/v1", api_key_env: MYBOX_KEY}
  ollama: {base_url: "http://gpu-box:11434/v1"}
prices:                         # $ per million tokens: input, output, cache read
  openai/<model>: [1.00, 4.00, 0.10]   # example numbers: copy them from the provider's price page
```

Things to know:

- **The model must support tool calls.** If it doesn't, ouro stops and says so. Small local
  models (under about 7B) often call tools badly; ouro sends broken calls back for the model
  to fix, but results will be weaker than with a large model.
- **Cost.** Claude prices are built in, and local models cost $0. For any other model, add
  its price under `prices:`. Without one, the cost shows as unknown, the dollar budget can't
  be enforced, and only `max_turns` limits the run.
- **Ollama's context window.** Ollama's default window is small for agent work. ouro asks for
  `ollama_num_ctx` tokens on each call and warns when a conversation gets near it. If your
  Ollama version ignores that, start it with `OLLAMA_CONTEXT_LENGTH=32768 ollama serve`.
  A bigger window needs more memory.
- **Skills carry over.** Skills are plain Markdown, so a skill learned with one model is used
  by any other. Each skill records which model wrote it (`ouro_learned_by`).
- **Learning can use a different model.** A strong task model with a cheap learning model
  works well, and so does the reverse when the task model is local.

**Privacy.** With a cloud provider, your task, the files the agent reads and the tool output
go to that provider, under its terms. With `ollama/` or `lmstudio/`, nothing leaves your
machine. The brain itself is always local.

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

`ouro bench` starts a fresh brain, runs version 1, learns, then runs version 2 with what it
learned. As a control, it also runs version 2 with an empty brain and no learning. The report
shows passes, skill reuse, turns and cost for each, and the learned-vs-empty comparison on the
same tasks, which separates real learning from luck. It never touches your own brain. With
Claude it costs real API money (an estimated $1 to $2 with the default models; `--no-control`
saves about a third). With a local model it's free but slow.

## Development

```bash
python -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
pytest
```

The tests run offline: a scripted fake client stands in for Claude, and a scripted
transport stands in for OpenAI-compatible servers.

## Roadmap

1. ✅ Agent, learning loop, skills, lessons, feedback, `ouro bench`
1b. ✅ Any model: OpenAI-compatible providers, local models, bench control group
1c. ✅ Documentation and `ouro undo` (this release)
2. Trust and the nightly check: replay, merge, shelf, pin, backup, `why`, `rollback`, `bisect`
3. Viewer (`ouro serve`), `ouro import` from your history, `ouro mcp` to share the brain with other agents
4. Practice mode, self-improving prompts and tools, skill packs
