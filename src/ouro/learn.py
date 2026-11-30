"""After a task: check the result, then save what worked as a skill or lesson.

Trust follows evidence. A check that ran (tests pass, a command exits 0) or your
"good" makes knowledge trusted. The model's own judgement only makes drafts. Text that
came from the web marks what was learned as untrusted, and it stays hidden until you
approve it.
"""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

from .brain import DRAFT, TRUSTED, Brain, slugify
from .config import Settings
from .pricing import cost_usd
from .providers import Backend, make_backend
from .redact import redact
from .tools import _safe_env

LEARN_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "skill": {
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": ["none", "create", "update"]},
                "name": {"type": "string"},
                "description": {"type": "string"},
                "instructions": {"type": "string"},
                "files": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {"path": {"type": "string"}, "content": {"type": "string"}},
                        "required": ["path", "content"],
                        "additionalProperties": False,
                    },
                },
            },
            "required": ["action", "name", "description", "instructions", "files"],
            "additionalProperties": False,
        },
        "lessons": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["skill", "lessons"],
    "additionalProperties": False,
}

LEARN_PROMPT = """You maintain the skill library of an AI agent. You are shown one task it just did.
Decide what is worth keeping so the next similar task goes faster and with fewer mistakes.

Skill rules:
- Save a skill only for a reusable procedure that worked. Use action "none" for one-off chat,
  trivial tasks, or runs that failed.
- If an existing skill covers this kind of task, use action "update" with its exact name and
  write the improved full instructions. Otherwise use "create" with a short kebab-case name.
- Generalize. Replace this task's specifics (file names, dates, URLs, values) with parameters
  the next task will supply. Start the description with "Use when" and say which tasks match.
- Instructions are a recipe in Markdown: inputs, numbered steps, pitfalls, how to verify.
- If a script did the real work, put a cleaned-up, parameterized version in files (for example
  {"path": "convert.py", ...}) and tell the recipe how to run it. Keep files small.
- Never include secrets, tokens, passwords or personal data.

Lessons: zero to three one-line facts or pitfalls that would help on other tasks too (for
example "pytest is not installed; use python -m unittest"). No lessons that only restate the
task. An empty list is fine."""


def run_check(command: str, workdir: Path, timeout_s: int = 300) -> dict[str, Any]:
    try:
        r = subprocess.run(command, shell=True, cwd=workdir, capture_output=True, text=True,
                           timeout=timeout_s, env=_safe_env())
        passed, output = r.returncode == 0, (r.stdout + r.stderr)[-3000:]
    except subprocess.TimeoutExpired:
        passed, output = False, f"check timed out after {timeout_s}s"
    return {"command": command, "passed": passed, "output": redact(output)}


def _evidence(run: dict[str, Any], user_good: bool) -> tuple[bool | None, str]:
    """(success, source). success is None when nothing reliable says how it went."""
    if user_good:
        return True, "your feedback"
    check = run.get("check")
    if check is not None:
        return bool(check["passed"]), "check"
    return None, "self"


def _transcript(run: dict[str, Any]) -> str:
    lines = [f"- {c['name']} {c['input']}" + (" -> ERROR " + c["output"][:300] if c["is_error"] else "")
             for c in run["tool_calls"][-40:]]
    return "\n".join(lines) or "(no tool calls)"


def _learn_prompt(brain: Brain, run: dict[str, Any], success: bool | None, source: str) -> str:
    known = "\n".join(f"- {s.name}: {s.description}" for s in brain.skills()) or "(none)"
    lessons = "\n".join(f"- {n.text}" for n in brain.notes("lesson")) or "(none)"
    outcome = {True: "SUCCEEDED", False: "FAILED", None: "UNKNOWN (no check ran)"}[success]
    check = run.get("check")
    return (
        f"Task: {run['task']}\n\n"
        f"Outcome: {outcome} (evidence: {source})\n"
        + (f"Check `{check['command']}` output:\n{check['output'][-1500:]}\n" if check else "")
        + f"Run status: {run['status']}, {run['turns']} turns\n"
        f"Skills it loaded: {', '.join(run['skills_loaded']) or 'none'}\n\n"
        f"Tool calls:\n{_transcript(run)}\n\n"
        f"Final answer:\n{run['final_text'][-2000:]}\n\n"
        f"Existing skills:\n{known}\n\nExisting lessons:\n{lessons}"
    )


def learn_backend(settings: Settings, client: Any = None) -> Backend:
    return make_backend(settings.learn_model, settings, anthropic_client=client)


def learn_from_run(client: Any, settings: Settings, brain: Brain, run: dict[str, Any], *,
                   user_good: bool = False, backend: Backend | None = None) -> tuple[list[str], float | None]:
    """Save skills and lessons from a finished run. Returns (ids saved, cost in USD or None if unknown).

    `client` is an Anthropic client to reuse (or None); `backend` overrides the learning model."""
    success, source = _evidence(run, user_good)
    if run["status"] not in ("done", "max_tokens") and success is not True:
        return [], 0.0

    backend = backend or learn_backend(settings, client)
    plan, usage, model = backend.complete_json(LEARN_PROMPT, _learn_prompt(brain, run, success, source), LEARN_SCHEMA)
    cost = cost_usd(model, usage, settings.prices, local=bool(getattr(backend.info, "local", False)))
    if not isinstance(plan, dict):
        return [], cost

    untrusted = bool(run.get("untrusted_input"))
    status = TRUSTED if success is True and not untrusted else DRAFT
    saved: list[str] = []

    sk = plan.get("skill") if isinstance(plan.get("skill"), dict) else {}
    files = [f for f in sk.get("files") or [] if isinstance(f, dict) and f.get("path") and "content" in f]
    if sk.get("action") in ("create", "update") and success is not False and sk.get("instructions"):
        skill = brain.save_skill(
            str(sk.get("name") or "skill"),
            redact(str(sk.get("description", ""))),
            redact(str(sk["instructions"])),
            files=[{"path": str(f["path"]), "content": redact(str(f["content"]))} for f in files],
            status=status,
            untrusted=untrusted,
            source_run=run["id"],
            learned_by=model,
        )
        saved.append(skill.name)

    lessons = plan.get("lessons") if isinstance(plan.get("lessons"), list) else []
    for text in lessons[:3]:
        if not isinstance(text, str) or not text.strip():
            continue
        note = brain.add_note("lesson", redact(text), status=status, untrusted=untrusted, source_run=run["id"])
        if note:
            saved.append(note.id)
    return saved, cost


def credit_skills(brain: Brain, run: dict[str, Any], success: bool | None) -> None:
    """Count each skill the run loaded as a use, a win or a loss."""
    for name in run.get("skills_loaded", []):
        brain.record_use(name, success)


def mark_good(client: Any, settings: Settings, brain: Brain, run: dict[str, Any], *,
              backend: Backend | None = None) -> tuple[list[str], float | None]:
    """`ouro good`: trust what this run taught, credit its skills, and learn from it if nothing was saved."""
    if run.get("feedback") == "good":
        return [], 0.0
    if run.get("check") is None:  # a check already credited the skills
        credit_skills(brain, run, True)
    promoted = [i for i in brain.items_from_run(run["id"]) if brain.set_trusted(i)]
    cost = 0.0
    if not any(brain.get_skill(i) for i in promoted):
        new, cost = learn_from_run(client, settings, brain, run, user_good=True, backend=backend)
        for i in new:
            brain.set_trusted(i)
        promoted += [i for i in new if i not in promoted]
    run["feedback"] = "good"
    run["learned"] = sorted(set(run.get("learned", [])) | set(promoted))
    brain.save_run(run)
    brain.commit(f"good: run {run['id']}")
    return promoted, cost


def mark_wrong(brain: Brain, run: dict[str, Any], correction: str | None) -> list[str]:
    """`ouro wrong "..."`: count a loss, send this run's skills back to draft, keep your correction as a rule."""
    if run.get("check") is None:
        credit_skills(brain, run, False)
    for item in brain.items_from_run(run["id"]):
        skill = brain.get_skill(item)
        if skill and skill.name == item:
            skill.status, skill.losses = DRAFT, skill.losses + 1
            brain.write_skill(skill)
    saved: list[str] = []
    if correction:
        note = brain.add_note("preference", redact(correction), status=TRUSTED, source_run=run["id"])
        if note:
            saved.append(note.id)
    run["feedback"] = "wrong"
    brain.save_run(run)
    brain.commit(f"wrong: run {run['id']}")
    return saved


def teach(brain: Brain, text: str) -> str | None:
    note = brain.add_note("preference", redact(text), status=TRUSTED, source_run="taught")
    if note:
        brain.commit(f"teach: {note.id}")
        return note.id
    return None


__all__ = ["learn_backend", "run_check", "learn_from_run", "credit_skills", "mark_good", "mark_wrong", "teach", "slugify"]
