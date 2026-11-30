"""Offline tests for the model adapter: a scripted transport stands in for OpenAI-compatible servers."""

import json

import pytest

from ouro import cli, providers
from ouro.config import Settings
from ouro.engine import Agent
from ouro.learn import learn_from_run
from ouro.pricing import cost_usd
from ouro.providers import BackendError, _HTTPStatus, _Unreachable, make_backend, resolve
from ouro.runner import do_task


def allow_all(_n, _i):
    return True


def reply(content=None, tool_calls=None, finish="stop", usage=(1000, 200, 0)):
    msg = {"role": "assistant", "content": content}
    if tool_calls:
        msg["tool_calls"] = tool_calls
    prompt, completion, cached = usage
    return {"choices": [{"message": msg, "finish_reason": finish}],
            "usage": {"prompt_tokens": prompt, "completion_tokens": completion,
                      "prompt_tokens_details": {"cached_tokens": cached}}}


def call(name, args, id_="call_1"):
    tc = {"type": "function", "function": {"name": name, "arguments": args if isinstance(args, str) else json.dumps(args)}}
    if id_ is not None:
        tc["id"] = id_
    return tc


class Transport:
    """Serves scripted replies (or raises scripted errors) and records every request."""

    def __init__(self, *replies):
        self.replies = list(replies)
        self.requests = []

    def __call__(self, url, headers, body):
        self.requests.append({"url": url, "headers": headers, "body": json.loads(json.dumps(body))})
        if not self.replies:
            raise AssertionError("Transport ran out of scripted replies")
        r = self.replies.pop(0)
        if isinstance(r, Exception):
            raise r
        return r


def http_error(code, message):
    return _HTTPStatus(code, json.dumps({"error": {"message": message}}))


def backend(spec, transport, settings=None):
    return make_backend(spec, settings or Settings(), transport=transport)


# ------------------------------------------------------------------ resolving names

def test_resolve_model_names():
    assert resolve("claude-haiku-5-5").kind == "anthropic"
    assert resolve("anthropic/claude-opus-5-5").model == "claude-opus-5-5"
    o = resolve("openai/gpt-5-mini")
    assert (o.kind, o.model, o.base_url, o.api_key_env) == ("openai", "gpt-5-mini", "https://api.openai.com/v1", "OPENAI_API_KEY")
    assert o.max_tokens_field == "max_completion_tokens"
    local = resolve("ollama/qwen3:8b")
    assert local.local and local.api_key_env is None and local.model == "qwen3:8b"
    assert resolve("openrouter/meta-llama/llama-4").model == "meta-llama/llama-4"
    with pytest.raises(ValueError, match="provider prefix"):
        resolve("gpt-5-mini")
    with pytest.raises(ValueError, match="unknown provider"):
        resolve("nope/model")


def test_user_providers_add_and_override():
    user = {"mybox": {"base_url": "http://10.0.0.5:8000/v1/", "api_key_env": "MYBOX_KEY"},
            "ollama": {"base_url": "http://gpu-box:11434/v1"}}
    box = resolve("mybox/llama", user)
    assert box.base_url == "http://10.0.0.5:8000/v1" and box.api_key_env == "MYBOX_KEY" and not box.local
    moved = resolve("ollama/qwen3", user)
    assert moved.base_url == "http://gpu-box:11434/v1" and moved.local


def test_config_loads_providers_and_prices(tmp_path):
    (tmp_path / "config.yaml").write_text(
        "task_model: mybox/llama\nproviders:\n  mybox: {base_url: 'http://x/v1'}\n"
        "prices:\n  mybox/llama: [1, 2]\nollama_num_ctx: 8192\n")
    s = Settings.load(tmp_path)
    assert s.providers["mybox"]["base_url"] == "http://x/v1" and s.ollama_num_ctx == 8192
    (tmp_path / "config.yaml").write_text("providers:\n  newone: {api_key_env: X}\n")
    with pytest.raises(ValueError, match="base_url"):
        Settings.load(tmp_path)


# ------------------------------------------------------------------------ pricing

def test_pricing_known_local_override_and_unknown():
    class U:
        input_tokens, output_tokens, cache_read_input_tokens, cache_creation_input_tokens = 1_000_000, 1_000_000, 0, 0

    assert cost_usd("claude-haiku-5-5", U()) == pytest.approx(0.60)
    assert cost_usd("anthropic/claude-haiku-5-5", U()) == pytest.approx(0.60)
    assert cost_usd("ollama/qwen3", U(), local=True) == 0.0
    assert cost_usd("openai/gpt-5-mini", U()) is None
    assert cost_usd("openai/gpt-5-mini", U(), {"openai/gpt-5-mini": [0.25, 2.0]}) == pytest.approx(2.25)
    assert cost_usd("claude-sonnet-9", U()) is not None  # an unlisted Claude is priced high, never free


# ------------------------------------------------------------ the agent loop on OpenAI-compatible

def test_tool_loop_over_openai_compatible(settings, brain, workdir, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    settings.prices = {"openai/gpt-5-mini": [0.25, 2.0, 0.025]}
    t = Transport(
        reply(tool_calls=[call("write_file", {"path": "hello.txt", "content": "hi"})], finish="tool_calls"),
        reply("Wrote it.", usage=(2000, 50, 1500)),
    )
    agent = Agent(settings, brain, backend=backend("openai/gpt-5-mini", t, settings), approver=allow_all)
    result = agent.run("write hello", workdir)
    assert result.status == "done" and result.final_text == "Wrote it." and result.turns == 2
    assert (workdir / "hello.txt").read_text() == "hi"
    assert result.cost_known and result.cost_usd > 0

    first, second = t.requests
    assert first["url"] == "https://api.openai.com/v1/chat/completions"
    assert first["headers"]["Authorization"] == "Bearer sk-test"
    body = first["body"]
    assert body["model"] == "gpt-5-mini" and body["max_completion_tokens"] == settings.max_tokens_per_turn
    assert body["messages"][0]["role"] == "system" and body["messages"][1] == {"role": "user", "content": "write hello"}
    assert {tl["function"]["name"] for tl in body["tools"]} >= {"read_file", "run_shell", "load_skill"}
    msgs = second["body"]["messages"]
    assert msgs[2]["role"] == "assistant" and msgs[2]["tool_calls"][0]["id"] == "call_1"
    assert msgs[3] == {"role": "tool", "tool_call_id": "call_1", "content": msgs[3]["content"]}
    assert "Wrote" in msgs[3]["content"] or "hello.txt" in msgs[3]["content"]


def test_missing_tool_call_ids_are_filled_in(settings, brain, workdir):
    t = Transport(
        reply(tool_calls=[call("list_dir", {}, id_=None), call("list_dir", {}, id_=None)]),
        reply("ok"),
    )
    Agent(settings, brain, backend=backend("ollama/qwen3", t)).run("t", workdir)
    msgs = t.requests[1]["body"]["messages"]
    ids = [c["id"] for c in msgs[2]["tool_calls"]]
    assert ids == ["call_ouro_1", "call_ouro_2"]
    assert [m["tool_call_id"] for m in msgs[3:5]] == ids


def test_bad_json_arguments_become_an_error_the_model_can_fix(settings, brain, workdir):
    asked = []
    t = Transport(
        reply(tool_calls=[call("write_file", '{"path": "a.txt", "content": "x"')]),  # cut off
        reply(tool_calls=[call("write_file", {"path": "a.txt", "content": "x"}, id_="call_2")]),
        reply("fixed"),
    )
    result = Agent(settings, brain, backend=backend("ollama/qwen3", t),
                   approver=lambda n, i: asked.append(n) or True).run("t", workdir)
    first = result.tool_calls[0]
    assert first["is_error"] and "not valid JSON" in first["output"]
    assert asked == ["write_file"]  # the broken call was never put to the user
    assert result.status == "done" and (workdir / "a.txt").read_text() == "x"
    # the broken arguments are replayed as sent, so the conversation stays consistent
    assert t.requests[1]["body"]["messages"][2]["tool_calls"][0]["function"]["arguments"].endswith('"x"')


def test_model_without_tool_support(settings, brain, workdir):
    t = Transport(http_error(400, "registry.ollama.ai/library/gemma2 does not support tools"))
    result = Agent(settings, brain, backend=backend("ollama/gemma2", t)).run("t", workdir)
    assert result.status == "error" and "doesn't support tool calls" in result.error


def test_missing_api_key_is_a_clear_error(settings, brain, workdir, monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    t = Transport()
    result = Agent(settings, brain, backend=backend("groq/llama-4", t)).run("t", workdir)
    assert "set GROQ_API_KEY" in result.error and t.requests == []


def test_local_server_not_running(settings, brain, workdir):
    t = Transport(_Unreachable("Connection refused"))
    result = Agent(settings, brain, backend=backend("ollama/qwen3", t)).run("t", workdir)
    assert "Is ollama running?" in result.error


def test_rate_limit_and_auth_errors(settings, brain, workdir, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "bad")
    with pytest.raises(BackendError) as e:
        backend("openai/gpt-5", Transport(http_error(401, "Incorrect API key"))).turn("s", [{"role": "user", "text": "t"}], [], 100)
    assert e.value.kind == "auth" and "Incorrect API key" in str(e.value)
    with pytest.raises(BackendError) as e:
        backend("openai/gpt-5", Transport(http_error(429, "slow down"))).turn("s", [{"role": "user", "text": "t"}], [], 100)
    assert e.value.kind == "rate"


def test_ollama_is_free_and_gets_a_bigger_context(settings, brain, workdir):
    settings.ollama_num_ctx = 16384
    t = Transport(reply("hi"))
    result = Agent(settings, brain, backend=backend("ollama/qwen3", t, settings)).run("t", workdir)
    assert t.requests[0]["url"] == "http://localhost:11434/v1/chat/completions"
    assert t.requests[0]["body"]["options"] == {"num_ctx": 16384}
    assert "Authorization" not in t.requests[0]["headers"]
    assert result.cost_known and result.cost_usd == 0.0


def test_context_warning_for_small_local_windows(settings, brain, workdir):
    settings.ollama_num_ctx = 200  # tiny on purpose
    events = []
    t = Transport(reply("hi"))
    Agent(settings, brain, backend=backend("ollama/qwen3", t, settings),
          on_event=lambda k, d: events.append((k, d))).run("t", workdir)
    assert any(k == "warning" and "context window" in d["text"] for k, d in events)


def test_unknown_price_warns_and_only_the_turn_limit_applies(settings, brain, workdir, monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "k")
    settings.max_usd_per_task, settings.max_turns = 0.000001, 3
    events = []
    t = Transport(*[reply(tool_calls=[call("list_dir", {}, id_=f"c{i}")]) for i in range(3)])
    result = Agent(settings, brain, backend=backend("openrouter/some/model", t, settings),
                   on_event=lambda k, d: events.append((k, d))).run("t", workdir)
    assert result.status == "budget_turns" and not result.cost_known
    warnings = [d["text"] for k, d in events if k == "warning"]
    assert len(warnings) == 1 and "price" in warnings[0]


# ----------------------------------------------------------------- learning on any model

PLAN = {"skill": {"action": "create", "name": "hello-files", "description": "Use when writing hello files.",
                  "instructions": "1. Write it.", "files": []}, "lessons": ["Paths are relative."]}


def test_complete_json_strict_schema():
    t = Transport(reply(json.dumps(PLAN)))
    plan, usage, model = backend("ollama/qwen3", t).complete_json("sys", "user", {"type": "object"})
    assert plan == PLAN and model == "ollama/qwen3" and usage.input_tokens == 1000
    rf = t.requests[0]["body"]["response_format"]
    assert rf["type"] == "json_schema" and rf["json_schema"]["strict"] is True


def test_complete_json_falls_back_and_retries():
    t = Transport(
        http_error(400, "response_format json_schema is not supported"),
        reply("Sure! Here you go: not json"),
        reply("```json\n" + json.dumps(PLAN) + "\n```"),
    )
    plan, usage, _ = backend("lmstudio/local", t).complete_json("sys", "user", {"type": "object"})
    assert plan == PLAN and usage.input_tokens == 2000  # both replies counted
    fallback, retry = t.requests[1]["body"], t.requests[2]["body"]
    assert fallback["response_format"] == {"type": "json_object"}
    assert "JSON schema" in fallback["messages"][0]["content"]
    assert retry["messages"][-1]["role"] == "user" and "valid JSON" in retry["messages"][-1]["content"]


def test_complete_json_gives_up_after_one_retry():
    t = Transport(reply("nope"), reply("still nope"))
    plan, _, _ = backend("ollama/qwen3", t).complete_json("sys", "user", {"type": "object"})
    assert plan is None and not t.replies


def _done_run(**kw):
    return {"id": "r1", "task": "write hello", "status": "done", "turns": 2, "skills_loaded": [],
            "tool_calls": [], "final_text": "ok", "check": {"command": "true", "passed": True, "output": ""},
            "untrusted_input": False, **kw}


def test_learning_with_another_model_records_who_learned(settings, brain):
    t = Transport(reply(json.dumps(PLAN)))
    saved, cost = learn_from_run(None, settings, brain, _done_run(), backend=backend("ollama/qwen3", t))
    assert "hello-files" in saved and cost == 0.0
    skill = brain.get_skill("hello-files")
    assert skill.learned_by == "ollama/qwen3" and skill.status == "trusted"
    assert "ouro_learned_by: ollama/qwen3" in (brain.home / "skills" / "hello-files" / "SKILL.md").read_text()


def test_learning_ignores_malformed_plans(settings, brain):
    odd = {"skill": "not an object", "lessons": [None, 3, "Real lesson."]}
    saved, _ = learn_from_run(None, settings, brain, _done_run(), backend=backend("ollama/q", Transport(reply(json.dumps(odd)))))
    assert saved == ["l-real-lesson"]


def test_learning_failure_does_not_lose_the_task(settings, brain, workdir):
    task = backend("ollama/qwen3", Transport(reply("all done")))
    learn = backend("ollama/qwen3", Transport(_Unreachable("refused")))
    run = do_task("t", workdir, settings, brain, task_backend=task, learn_backend=learn)
    assert run["status"] == "done" and "Is ollama running?" in run["learn_error"]
    assert brain.load_run(run["id"])["id"] == run["id"]


# ------------------------------------------------------------------------------ CLI

def test_cli_uses_another_provider_without_a_claude_key(tmp_path, capsys, monkeypatch):
    def no_claude():
        raise AssertionError("a Claude client was created for an Ollama run")

    t = Transport(reply("hello from qwen"), reply(json.dumps({"skill": {"action": "none", "name": "", "description": "",
                                                                         "instructions": "", "files": []}, "lessons": []})))
    monkeypatch.setattr(cli, "_client", no_claude)
    monkeypatch.setattr(providers, "http_post", t)
    code = cli.main(["--home", str(tmp_path / "b"), "say hi", "--dir", str(tmp_path),
                     "--model", "ollama/qwen3", "--learn-model", "ollama/qwen3"])
    out = capsys.readouterr()
    assert code == 0 and "hello from qwen" in out.out and "$0.0000" in out.err
    assert t.requests[0]["body"]["model"] == "qwen3"


def test_cli_reports_unknown_models(tmp_path, capsys):
    assert cli.main(["--home", str(tmp_path / "b"), "say hi", "--model", "gpt-5"]) == 1
    assert "provider prefix" in capsys.readouterr().err
