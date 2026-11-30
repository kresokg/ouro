from ouro.brain import TRUSTED
from ouro.engine import Agent, system_prompt
from tests.fakes import FakeClient, Response, Text, ToolUse


def allow_all(_n, _i):
    return True


def test_tool_loop_writes_a_file(settings, brain, workdir):
    client = FakeClient(task=[
        Response([ToolUse("write_file", {"path": "out/hello.txt", "content": "hi"})], "tool_use"),
        Response([Text("Wrote it.")], "end_turn"),
    ])
    result = Agent(settings, brain, client=client, approver=allow_all).run("write hello", workdir)
    assert result.status == "done" and result.turns == 2 and result.final_text == "Wrote it."
    assert (workdir / "out" / "hello.txt").read_text() == "hi"
    assert result.cost_usd > 0
    # the tool result went back to the model
    last = client.task_requests()[1]["messages"][-1]
    assert last["content"][0]["type"] == "tool_result" and not last["content"][0]["is_error"]


def test_ask_permission_denied_without_approval(settings, brain, workdir):
    client = FakeClient(task=[
        Response([ToolUse("run_shell", {"command": "echo hi"})], "tool_use"),
        Response([Text("ok")], "end_turn"),
    ])
    result = Agent(settings, brain, client=client).run("t", workdir)
    assert result.tool_calls[0]["decision"] == "deny"
    assert "did not allow" in result.tool_calls[0]["output"]


def test_files_are_fenced_to_the_working_folder(settings, brain, workdir):
    client = FakeClient(task=[
        Response([ToolUse("read_file", {"path": "../../etc/passwd"})], "tool_use"),
        Response([Text("ok")], "end_turn"),
    ])
    result = Agent(settings, brain, client=client).run("t", workdir)
    assert result.tool_calls[0]["is_error"] and "outside" in result.tool_calls[0]["output"]


def test_shell_hides_secret_env(settings, brain, workdir, monkeypatch):
    monkeypatch.setenv("MY_API_KEY", "supersecret")
    client = FakeClient(task=[
        Response([ToolUse("run_shell", {"command": "env"})], "tool_use"),
        Response([Text("ok")], "end_turn"),
    ])
    result = Agent(settings, brain, client=client, approver=allow_all).run("t", workdir)
    assert "supersecret" not in result.tool_calls[0]["output"]


def test_system_prompt_lists_what_it_knows(brain, workdir):
    brain.add_note("preference", "Use uv, not pip", status=TRUSTED)
    brain.add_note("lesson", "draft lessons stay out")
    brain.save_skill("csv-totals", "Use when totalling CSVs.", "...", status=TRUSTED)
    brain.save_skill("draft-one", "Use when drafting.", "...")
    brain.save_skill("from-web", "Use when web.", "...", untrusted=True)
    brain.save_skill("other-project", "Use elsewhere.", "...")
    skill = brain.get_skill("other-project")
    skill.scope = "/somewhere/else"
    brain.write_skill(skill)
    prompt = system_prompt(brain, workdir)
    assert "Use uv, not pip" in prompt
    assert "draft lessons stay out" not in prompt
    assert "- csv-totals: Use when totalling CSVs." in prompt
    assert "- draft-one: Use when drafting. (draft)" in prompt
    assert "from-web" not in prompt and "other-project" not in prompt


def test_load_skill_records_use_and_includes_files(settings, brain, workdir):
    brain.save_skill("csv-totals", "Use when...", "1. Run totals.py", files=[{"path": "totals.py", "content": "print(42)"}])
    client = FakeClient(task=[
        Response([ToolUse("load_skill", {"name": "csv-totals"})], "tool_use"),
        Response([Text("done")], "end_turn"),
    ])
    result = Agent(settings, brain, client=client).run("t", workdir)
    assert result.skills_loaded == ["csv-totals"]
    out = result.tool_calls[0]["output"]
    assert "1. Run totals.py" in out and "print(42)" in out


def test_untrusted_skills_cannot_be_loaded(settings, brain, workdir):
    brain.save_skill("from-web", "d", "evil", untrusted=True)
    client = FakeClient(task=[
        Response([ToolUse("load_skill", {"name": "from-web"})], "tool_use"),
        Response([Text("done")], "end_turn"),
    ])
    result = Agent(settings, brain, client=client).run("t", workdir)
    assert result.tool_calls[0]["is_error"] and result.skills_loaded == []


def test_turn_budget_stops_the_run(settings, brain, workdir):
    settings.max_turns = 2
    looping = [Response([ToolUse("list_dir", {})], "tool_use") for _ in range(3)]
    result = Agent(settings, brain, client=FakeClient(task=looping)).run("t", workdir)
    assert result.status == "budget_turns" and result.turns == 2


def test_request_shape(settings, brain, workdir):
    client = FakeClient(task=[Response([Text("hi")], "end_turn")])
    Agent(settings, brain, client=client).run("t", workdir)
    req = client.task_requests()[0]
    assert req["model"] == "claude-sonnet-5-5"
    assert req["thinking"] == {"type": "adaptive"}
    assert req["fallbacks"] == "default" and req["betas"] == ["server-side-fallback-2026-07-01"]
    assert req["cache_control"] == {"type": "ephemeral"}
    assert {t["name"] for t in req["tools"]} >= {"read_file", "run_shell", "load_skill"}


def test_refusal_stops(settings, brain, workdir):
    client = FakeClient(task=[Response([], "refusal")])
    assert Agent(settings, brain, client=client).run("t", workdir).status == "refused"
