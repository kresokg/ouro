"""One neutral interface to every model ouro can use.

    claude-sonnet-5-5            Anthropic (native): caching, thinking, effort, fallbacks
    openai/<model>               OpenAI
    gemini/<model>               Google Gemini (OpenAI-compatible endpoint)
    openrouter/<model>           OpenRouter
    groq/<model>                 Groq
    ollama/<model>               Ollama on this machine (free, no key)
    lmstudio/<model>             LM Studio on this machine (free, no key)
    <your-name>/<model>          any OpenAI-compatible server you add under `providers:`

The agent loop keeps a neutral conversation (user text, assistant text and tool calls, tool
results). Each backend translates it to its own wire format and back.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Any, Callable

ANTHROPIC = "anthropic"

# Built-in OpenAI-compatible providers. Users can add or override these under `providers:`.
OPENAI_COMPATIBLE: dict[str, dict[str, Any]] = {
    "openai": {"base_url": "https://api.openai.com/v1", "api_key_env": "OPENAI_API_KEY",
               "max_tokens_field": "max_completion_tokens"},
    "gemini": {"base_url": "https://generativelanguage.googleapis.com/v1beta/openai", "api_key_env": "GEMINI_API_KEY"},
    "openrouter": {"base_url": "https://openrouter.ai/api/v1", "api_key_env": "OPENROUTER_API_KEY"},
    "groq": {"base_url": "https://api.groq.com/openai/v1", "api_key_env": "GROQ_API_KEY"},
    "ollama": {"base_url": "http://localhost:11434/v1", "api_key_env": None, "local": True},
    "lmstudio": {"base_url": "http://localhost:1234/v1", "api_key_env": None, "local": True},
}

FALLBACK_BETA = "server-side-fallback-2026-07-01"
FALLBACK_MODELS = {"claude-fable-5-2", "claude-opus-5-5", "claude-opus-5", "claude-sonnet-5-5"}


class BackendError(Exception):
    """A model call failed. `kind` is one of auth, rate, connection, bad_request, no_tools, other."""

    def __init__(self, message: str, kind: str = "other"):
        super().__init__(message)
        self.kind = kind


@dataclass
class ToolCall:
    id: str
    name: str
    input: dict[str, Any]
    bad_arguments: str | None = None  # set when the model sent arguments that aren't valid JSON


@dataclass
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_input_tokens: int = 0
    cache_creation_input_tokens: int = 0


@dataclass
class Turn:
    text: str
    tool_calls: list[ToolCall]
    stop: str  # done | tool_use | max_tokens | refusal | pause
    usage: Usage
    model: str  # the provider-qualified model that answered
    raw: Any = None  # provider-specific reply, replayed unchanged where the provider needs it


@dataclass
class ProviderInfo:
    name: str
    kind: str  # anthropic | openai
    model: str  # the model name the provider expects
    base_url: str = ""
    api_key_env: str | None = None
    max_tokens_field: str = "max_tokens"
    local: bool = False
    extra: dict[str, Any] = field(default_factory=dict)

    @property
    def spec(self) -> str:
        return self.model if self.kind == ANTHROPIC else f"{self.name}/{self.model}"


def resolve(spec: str, user_providers: dict[str, dict[str, Any]] | None = None) -> ProviderInfo:
    """Turn a model name like 'ollama/qwen3' or 'claude-haiku-5-5' into provider details."""
    spec = spec.strip()
    if "/" not in spec:
        if spec.startswith("claude"):
            return ProviderInfo(ANTHROPIC, ANTHROPIC, spec)
        raise ValueError(f"'{spec}': add a provider prefix, e.g. openai/{spec} or ollama/{spec}")
    prefix, model = spec.split("/", 1)
    if prefix == ANTHROPIC:
        return ProviderInfo(ANTHROPIC, ANTHROPIC, model)
    cfg = {**OPENAI_COMPATIBLE.get(prefix, {}), **(user_providers or {}).get(prefix, {})}
    if not cfg.get("base_url"):
        known = ", ".join(sorted([ANTHROPIC, *OPENAI_COMPATIBLE, *(user_providers or {})]))
        raise ValueError(f"unknown provider '{prefix}'. Known: {known}. Add others under `providers:` in config.yaml")
    return ProviderInfo(prefix, "openai", model, base_url=cfg["base_url"].rstrip("/"),
                        api_key_env=cfg.get("api_key_env"),
                        max_tokens_field=cfg.get("max_tokens_field", "max_tokens"),
                        local=bool(cfg.get("local", False)),
                        extra={k: v for k, v in cfg.items() if k not in
                               {"base_url", "api_key_env", "max_tokens_field", "local"}})


# --------------------------------------------------------------------------- Anthropic

def _dump(block: Any) -> dict[str, Any]:
    return block if isinstance(block, dict) else block.model_dump(exclude_none=True)


class AnthropicBackend:
    def __init__(self, info: ProviderInfo, client: Any | None = None, effort: str = "medium"):
        self.info, self.effort = info, effort
        if client is None:
            import anthropic

            client = anthropic.Anthropic()
        self.client = client

    @staticmethod
    def to_wire(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for m in messages:
            if m["role"] == "user":
                out.append({"role": "user", "content": m["text"]})
            elif m["role"] == "assistant":
                content = m.get("raw") or (
                    ([{"type": "text", "text": m["text"]}] if m["text"] else [])
                    + [{"type": "tool_use", "id": c.id, "name": c.name, "input": c.input} for c in m["tool_calls"]])
                out.append({"role": "assistant", "content": content})
            else:
                out.append({"role": "user", "content": [
                    {"type": "tool_result", "tool_use_id": r["id"], "content": r["content"], "is_error": r["is_error"]}
                    for r in m["results"]]})
        return out

    def _call(self, fn: Callable[..., Any], **req: Any) -> Any:
        import anthropic

        try:
            return fn(**req)
        except anthropic.AuthenticationError:
            raise BackendError("Not signed in to the Claude API: set ANTHROPIC_API_KEY or run `ant auth login`.", "auth")
        except anthropic.RateLimitError as e:
            raise BackendError(f"Claude API rate limit: {e.message}", "rate")
        except anthropic.APIStatusError as e:
            raise BackendError(f"Claude API error {e.status_code}: {e.message}", "bad_request")
        except anthropic.APIConnectionError as e:
            raise BackendError(f"Can't reach the Claude API (connection error): {e}", "connection")

    @staticmethod
    def _usage(u: Any) -> Usage:
        get = lambda k: getattr(u, k, None) or 0  # noqa: E731
        return Usage(get("input_tokens"), get("output_tokens"), get("cache_read_input_tokens"),
                     get("cache_creation_input_tokens"))

    def turn(self, system: str, messages: list[dict[str, Any]], tools: list[dict[str, Any]],
             max_tokens: int) -> Turn:
        req: dict[str, Any] = {
            "model": self.info.model,
            "max_tokens": max_tokens,
            "system": system,
            "messages": self.to_wire(messages),
            "tools": tools,
            "thinking": {"type": "adaptive"},
            "output_config": {"effort": self.effort},
            "cache_control": {"type": "ephemeral"},
        }
        if self.info.model in FALLBACK_MODELS:
            req["betas"] = [FALLBACK_BETA]
            req["fallbacks"] = "default"
        r = self._call(self.client.beta.messages.create, **req)
        calls = [ToolCall(b.id, b.name, dict(b.input or {})) for b in r.content if getattr(b, "type", None) == "tool_use"]
        text = "\n".join(b.text for b in r.content if getattr(b, "type", None) == "text")
        stop = {"end_turn": "done", "tool_use": "tool_use", "max_tokens": "max_tokens",
                "refusal": "refusal", "pause_turn": "pause"}.get(r.stop_reason, "done")
        if calls and stop == "done":
            stop = "tool_use"
        return Turn(text, calls, stop, self._usage(r.usage), getattr(r, "model", None) or self.info.model,
                    raw=[_dump(b) for b in r.content])

    def complete_json(self, system: str, user: str, schema: dict[str, Any],
                      max_tokens: int = 8000) -> tuple[dict[str, Any] | None, Usage, str]:
        r = self._call(self.client.messages.create, model=self.info.model, max_tokens=max_tokens, system=system,
                       messages=[{"role": "user", "content": user}],
                       output_config={"effort": "low", "format": {"type": "json_schema", "schema": schema}})
        model = getattr(r, "model", None) or self.info.model
        if r.stop_reason == "refusal":
            return None, self._usage(r.usage), model
        text = next((b.text for b in r.content if getattr(b, "type", None) == "text"), "")
        try:
            return json.loads(text), self._usage(r.usage), model
        except json.JSONDecodeError:
            return None, self._usage(r.usage), model


# ------------------------------------------------------------------ OpenAI-compatible

Transport = Callable[[str, dict[str, str], dict[str, Any]], dict[str, Any]]


def http_post(url: str, headers: dict[str, str], body: dict[str, Any], timeout: int = 600) -> dict[str, Any]:
    req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json", **headers})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", errors="replace")[:800]
        raise _HTTPStatus(e.code, detail)
    except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
        raise _Unreachable(str(getattr(e, "reason", e)))


class _HTTPStatus(Exception):
    def __init__(self, code: int, detail: str):
        super().__init__(f"HTTP {code}: {detail}")
        self.code, self.detail = code, detail


class _Unreachable(Exception):
    pass


def _error_message(detail: str) -> str:
    try:
        err = json.loads(detail).get("error")
        return err.get("message", detail) if isinstance(err, dict) else str(err or detail)
    except (json.JSONDecodeError, AttributeError):
        return detail


class OpenAICompatBackend:
    def __init__(self, info: ProviderInfo, transport: Transport | None = None, num_ctx: int | None = None):
        self.info = info
        self.transport = transport or http_post
        self.num_ctx = num_ctx
        self._ids = 0

    def _headers(self) -> dict[str, str]:
        env = self.info.api_key_env
        if not env:
            return {}
        key = os.environ.get(env)
        if not key:
            raise BackendError(f"{self.info.name}: set {env} to use {self.info.spec}.", "auth")
        return {"Authorization": f"Bearer {key}"}

    def _post(self, body: dict[str, Any]) -> dict[str, Any]:
        url = f"{self.info.base_url}/chat/completions"
        try:
            return self.transport(url, self._headers(), body)
        except _Unreachable as e:
            hint = f" Is {self.info.name} running?" if self.info.local else ""
            raise BackendError(f"Can't reach {self.info.base_url}: {e}.{hint}", "connection")
        except _HTTPStatus as e:
            msg = _error_message(e.detail)
            if "support" in msg.lower() and "tool" in msg.lower():
                raise BackendError(f"{self.info.spec} doesn't support tool calls. Pick a model that does.", "no_tools")
            kind = {401: "auth", 403: "auth", 429: "rate"}.get(e.code, "bad_request")
            raise BackendError(f"{self.info.name} error {e.code}: {msg}", kind)

    def _new_id(self) -> str:
        self._ids += 1
        return f"call_ouro_{self._ids}"

    @staticmethod
    def to_wire(system: str, messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = [{"role": "system", "content": system}]
        for m in messages:
            if m["role"] == "user":
                out.append({"role": "user", "content": m["text"]})
            elif m["role"] == "assistant":
                msg: dict[str, Any] = {"role": "assistant", "content": m["text"] or None}
                if m["tool_calls"]:
                    msg["tool_calls"] = [{"id": c.id, "type": "function", "function": {
                        "name": c.name,
                        "arguments": c.bad_arguments if c.bad_arguments is not None else json.dumps(c.input)}}
                        for c in m["tool_calls"]]
                out.append(msg)
            else:
                out += [{"role": "tool", "tool_call_id": r["id"], "content": r["content"]} for r in m["results"]]
        return out

    def _body(self, messages: list[dict[str, Any]], max_tokens: int, **extra: Any) -> dict[str, Any]:
        body: dict[str, Any] = {"model": self.info.model, "messages": messages,
                                self.info.max_tokens_field: max_tokens, **extra}
        if self.info.name == "ollama" and self.num_ctx:
            body["options"] = {"num_ctx": self.num_ctx}
        return body

    @staticmethod
    def _usage(data: dict[str, Any]) -> Usage:
        u = data.get("usage") or {}
        cached = ((u.get("prompt_tokens_details") or {}).get("cached_tokens")) or 0
        return Usage(max((u.get("prompt_tokens") or 0) - cached, 0), u.get("completion_tokens") or 0, cached, 0)

    def turn(self, system: str, messages: list[dict[str, Any]], tools: list[dict[str, Any]],
             max_tokens: int) -> Turn:
        wire_tools = [{"type": "function", "function": {
            "name": t["name"], "description": t["description"], "parameters": t["input_schema"]}} for t in tools]
        data = self._post(self._body(self.to_wire(system, messages), max_tokens, tools=wire_tools))
        try:
            choice = data["choices"][0]
            msg = choice["message"]
        except (KeyError, IndexError, TypeError):
            raise BackendError(f"{self.info.spec} sent a reply ouro can't read: {str(data)[:300]}")
        calls: list[ToolCall] = []
        for tc in msg.get("tool_calls") or []:
            fn = tc.get("function") or {}
            args = fn.get("arguments")
            try:
                parsed = args if isinstance(args, dict) else json.loads(args or "{}")
                bad = None if isinstance(parsed, dict) else str(args)
            except json.JSONDecodeError:
                parsed, bad = {}, str(args)
            calls.append(ToolCall(tc.get("id") or self._new_id(), fn.get("name", ""),
                                  parsed if isinstance(parsed, dict) else {}, bad))
        finish = choice.get("finish_reason")
        stop = {"length": "max_tokens", "content_filter": "refusal"}.get(finish, "tool_use" if calls else "done")
        if calls:
            stop = "tool_use"
        return Turn(msg.get("content") or "", calls, stop, self._usage(data), self.info.spec, raw=None)

    def complete_json(self, system: str, user: str, schema: dict[str, Any],
                      max_tokens: int = 8000) -> tuple[dict[str, Any] | None, Usage, str]:
        msgs = [{"role": "system", "content": system}, {"role": "user", "content": user}]
        total = Usage()

        def add(u: Usage) -> None:
            total.input_tokens += u.input_tokens
            total.output_tokens += u.output_tokens
            total.cache_read_input_tokens += u.cache_read_input_tokens

        strict = {"type": "json_schema", "json_schema": {"name": "result", "schema": schema, "strict": True}}
        try:
            data = self._post(self._body(msgs, max_tokens, response_format=strict))
        except BackendError as e:
            if e.kind != "bad_request":
                raise
            # No strict schema support: plain JSON mode with the schema in the prompt.
            msgs[0]["content"] = system + "\n\nReply with one JSON object that matches this JSON schema:\n" + json.dumps(schema)
            data = self._post(self._body(msgs, max_tokens, response_format={"type": "json_object"}))
        for attempt in range(2):
            add(self._usage(data))
            text = ((data.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
            parsed = _parse_json_object(text)
            if parsed is not None:
                return parsed, total, self.info.spec
            if attempt == 0:  # one retry, with the broken reply shown back
                msgs += [{"role": "assistant", "content": text},
                         {"role": "user", "content": "That was not one valid JSON object. Reply with only the JSON object."}]
                data = self._post(self._body(msgs, max_tokens, response_format={"type": "json_object"}))
        return None, total, self.info.spec


def _parse_json_object(text: str) -> dict[str, Any] | None:
    text = text.strip()
    if text.startswith("```"):
        text = text.strip("`")
        text = text[text.find("{"):] if "{" in text else text
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end <= start:
        return None
    try:
        value = json.loads(text[start:end + 1])
    except json.JSONDecodeError:
        return None
    return value if isinstance(value, dict) else None


# -------------------------------------------------------------------------- factory

Backend = AnthropicBackend | OpenAICompatBackend


def make_backend(spec: str, settings: Any, *, anthropic_client: Any | None = None,
                 transport: Transport | None = None) -> Backend:
    info = resolve(spec, getattr(settings, "providers", None))
    if info.kind == ANTHROPIC:
        return AnthropicBackend(info, anthropic_client, effort=getattr(settings, "task_effort", "medium"))
    return OpenAICompatBackend(info, transport, num_ctx=getattr(settings, "ollama_num_ctx", None))
