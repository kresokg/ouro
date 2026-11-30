# Models and providers

ouro works with Claude natively and with any model behind an OpenAI-compatible API. Name
a model with its provider in front.

| Model name | Provider | Key (environment variable) | Cost |
| --- | --- | --- | --- |
| `claude-sonnet-5-5`, `claude-haiku-5-5`, `claude-opus-5-5`, ... | Anthropic | `ANTHROPIC_API_KEY` | built in |
| `openai/<model>` | OpenAI | `OPENAI_API_KEY` | add under `prices:` |
| `gemini/<model>` | Google Gemini | `GEMINI_API_KEY` | add under `prices:` |
| `openrouter/<vendor>/<model>` | OpenRouter | `OPENROUTER_API_KEY` | add under `prices:` |
| `groq/<model>` | Groq | `GROQ_API_KEY` | add under `prices:` |
| `ollama/<model>` | Ollama on `localhost:11434` | none | $0 |
| `lmstudio/<model>` | LM Studio on `localhost:1234` | none | $0 |
| `<name>/<model>` | Your own server, defined under `providers:` | optional | $0 if `local: true` |

Claude models also work as `anthropic/claude-...`. A name without a prefix that doesn't
start with `claude` is an error, so a typo never sends your data to the wrong place.

## Why "OpenAI-compatible"?

Nearly every model server, local or cloud, accepts the same request format, the one OpenAI's
API introduced. By speaking it, ouro reaches all of them with one small adapter and no extra
packages. It doesn't involve OpenAI: with Ollama, nothing leaves your computer. Claude gets
its own adapter so ouro can use prompt caching, adaptive thinking and automatic fallbacks.

A server that speaks some other format can sit behind a translator such as LiteLLM, or get
its own backend in `providers.py` (see [Architecture](architecture.md)).

## What a model needs

- **Tool calls.** ouro works through tools, so the model must support function/tool
  calling. If it doesn't, ouro stops with "doesn't support tool calls".
- **Enough skill.** Agent work is hard for small models. Models around 7–8B parameters and
  up (for example Qwen3, Llama 3.1+, Mistral, gpt-oss) call tools reasonably well. Models
  under that often send broken or pointless calls. ouro sends broken calls back with the
  error so the model can fix them, but expect weaker results.
- **A large context window.** A task with a few files and tool outputs easily uses 10–30k
  tokens.

## Local models

### Ollama

```bash
ollama pull qwen3:8b
ouro "summarize notes.txt" --model ollama/qwen3:8b
```

Ollama's default context window is small for agent work. ouro asks Ollama for
`ollama_num_ctx` tokens (default 32768) on every call and warns when a conversation gets
close to it. If your Ollama version ignores the request, start it with a bigger window:

```bash
OLLAMA_CONTEXT_LENGTH=32768 ollama serve
```

### LM Studio

Load a model, start the local server in LM Studio, then use `--model lmstudio/<model>` with
the model name LM Studio shows.

### llama.cpp, vLLM and other servers

```yaml
providers:
  llamacpp: {base_url: "http://localhost:8080/v1", local: true}
```

then `--model llamacpp/<model>`.

### Another computer on your network

Run Ollama on a stronger machine and point ouro at it:

```yaml
providers:
  ollama: {base_url: "http://192.168.1.50:11434/v1"}
```

(start Ollama there with `OLLAMA_HOST=0.0.0.0 ollama serve` so it accepts connections).
Your data stays on your network.

### How much memory?

Roughly, a model quantized to 4 bits needs a little over half a gigabyte per billion
parameters, plus room for the context window.

| Model size | Memory (RAM or GPU) | Good for ouro? |
| --- | --- | --- |
| 1–3B | 2–4 GB | Not really: unreliable tool calls |
| 7–8B | 6–8 GB | Usable for simple tasks |
| 14B | 10–12 GB | Good |
| 30B+ | 20 GB+ | Very good |

On a machine with 4 GB of RAM, use a cloud model (Claude Haiku is cheap) or a local model on
another machine.

## Mixing models

The task model and the learning model can differ:

```bash
ouro "..." --model ollama/qwen3:8b --learn-model claude-haiku-5-5   # free work, cheap good skills
ouro "..." --model claude-sonnet-5-5 --learn-model ollama/qwen3:8b  # paid work, free learning
```

Skills are plain Markdown, so a skill learned with one model is used by any other. Each skill
records the model that wrote it (`ouro_learned_by`), so you can spot and review skills from
weaker models.

For learning, ouro asks for JSON that follows a strict schema. If a server doesn't support
that, ouro falls back to plain JSON mode with the schema in the prompt, and retries once if
the reply isn't valid JSON.

## Prices

Claude prices are built in. Local providers cost $0. For anything else, add the price so the
dollar budget works:

```yaml
prices:
  openai/<model>: [1.00, 4.00, 0.10]   # input, output, cached input; $ per million tokens
```

Without a price, cost shows as "cost unknown" and only the turn limit protects you.

## Privacy

With a cloud provider, the task, the files the agent reads and the tool output are sent to
that provider and handled under its terms. With `ollama/`, `lmstudio/` or your own server,
nothing leaves your machine or network. The brain is always local.
