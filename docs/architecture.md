# Architecture

ouro is about 2,000 lines of Python with two dependencies (`anthropic` and `pyyaml`).

```
src/ouro/
  cli.py        command line: parses commands, asks for tool approval, prints progress
  runner.py     one task end to end: run -> check -> credit skills -> learn -> save -> commit
  engine.py     the agent loop, the system prompt, permission checks, budgets, run records
  providers.py  the model adapter: Claude native + any OpenAI-compatible server
  learn.py      the learning step, checks, feedback (good / wrong / teach)
  brain.py      skills, lessons, preferences and runs as files in a git repo
  tools.py      read_file, write_file, edit_file, list_dir, run_shell, fetch_url, load_skill
  config.py     settings and config.yaml
  pricing.py    model prices and cost per call
  redact.py     secret redaction
  bench.py      the learning benchmark
```

## One task, step by step

```
cli.cmd_run
  └─ runner.do_task
       ├─ engine.Agent.run
       │    ├─ system_prompt(brain, workdir)       preferences + trusted lessons + skill index
       │    ├─ loop: backend.turn(...)             one model call (providers.py)
       │    │        _run_tool(...) for each call   permission -> approver -> tool
       │    └─ RunResult
       ├─ engine.run_record                        redacted log
       ├─ learn.run_check                          the --check command
       ├─ learn.credit_skills                      wins / losses for skills it loaded
       ├─ learn.learn_from_run                     learning model -> skill + lessons
       ├─ brain.save_run
       └─ brain.commit
```

## The model adapter

The agent loop keeps a **neutral conversation**, independent of any provider:

```python
{"role": "user", "text": "..."}
{"role": "assistant", "text": "...", "tool_calls": [ToolCall(id, name, input, bad_arguments)], "raw": ...}
{"role": "tool_results", "results": [{"id": "...", "content": "...", "is_error": False}]}
```

Each backend has two methods:

- `turn(system, messages, tools, max_tokens) -> Turn` for the agent loop. `Turn` holds the
  text, tool calls, a stop reason (`done`, `tool_use`, `max_tokens`, `refusal`, `pause`),
  token usage and the model that answered.
- `complete_json(system, user, schema) -> (dict | None, Usage, model)` for learning.

Errors become `BackendError` with a `kind` (`auth`, `rate`, `connection`, `bad_request`,
`no_tools`, `other`), which the loop reports as the run's error.

**AnthropicBackend** uses the Anthropic SDK with adaptive thinking, an effort level, prompt
caching and, on models that support it, server-side fallbacks. It replays Claude's own
content blocks (`raw`) so thinking blocks stay intact between turns.

**OpenAICompatBackend** posts to `<base_url>/chat/completions` with `urllib`. It converts
tools to `functions`, fills in missing tool-call ids, flags arguments that aren't valid JSON
so the loop can return an error instead of crashing, adds Ollama's `num_ctx`, and for
learning tries a strict JSON schema, then JSON mode, then one retry.

`make_backend(spec, settings)` picks the backend from the model name via `resolve()`.

### Adding a provider

- **OpenAI-compatible:** add an entry to `OPENAI_COMPATIBLE` in `providers.py` (base URL,
  key variable, and `max_tokens_field` if it differs), or just use `providers:` in config.
- **A different API:** write a class with `info`, `turn()` and `complete_json()` that maps
  the neutral conversation to that API, and return it from `make_backend`. Add tests with a
  scripted transport like `tests/test_providers.py`.

## Design rules

- **Evidence decides trust.** Checks and your feedback make things trusted; the model's own
  judgement only makes drafts; web input makes things untrusted.
- **Plain files, git history.** No database. Everything is readable, editable and revertible.
- **Fail safe.** Unknown model names, unknown settings and missing keys are clear errors.
  A failed learning step never loses the task's result.
- **Few dependencies.** HTTP uses the standard library.

## Development

```bash
python -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
pytest -q
```

The tests run offline: `tests/fakes.py` scripts Claude's replies, and a scripted transport
stands in for OpenAI-compatible servers. CI runs them on Python 3.11, 3.12 and 3.13.

| Test file | Covers |
| --- | --- |
| `test_brain.py` | skills, notes, trust, files, runs |
| `test_engine.py` | the agent loop, permissions, fencing, budgets, request shape |
| `test_learning.py` | learning, feedback, trust rules, web quarantine, errors |
| `test_providers.py` | model names, both backends, errors, JSON learning, prices, CLI with other providers |
| `test_bench.py` | demo tasks are valid, the bench and its control group |
| `test_cli.py` | the command line |
