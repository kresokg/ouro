"""One task from start to finish: run it, check it, learn from it, commit the brain."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .brain import Brain
from .config import Settings
from .engine import Agent, Approver, EventSink, run_record
from .learn import credit_skills, learn_from_run, run_check


def do_task(task: str, workdir: Path, settings: Settings, brain: Brain, *, client: Any,
            check: str | None = None, approver: Approver | None = None,
            on_event: EventSink | None = None, learn: bool = True) -> dict[str, Any]:
    """Returns the saved run record, with `learn_cost_usd` and `total_cost_usd` added."""
    workdir = Path(workdir).resolve()
    agent = Agent(settings, brain, client=client, approver=approver, on_event=on_event)
    result = agent.run(task, workdir)
    run = run_record(result, workdir, settings.task_model)

    success: bool | None = None
    if check and result.status != "error":
        run["check"] = run_check(check, workdir)
        success = run["check"]["passed"]
        if on_event:
            on_event("check", run["check"])
    credit_skills(brain, run, success)

    learn_cost = 0.0
    if learn and result.status != "error":
        run["learned"], learn_cost = learn_from_run(client, settings, brain, run)
    run["learn_cost_usd"] = round(learn_cost, 6)
    run["total_cost_usd"] = round(run["cost_usd"] + learn_cost, 6)
    brain.save_run(run)
    summary = ", ".join(run["learned"]) or "nothing new"
    brain.commit(f"run {run['id']}: learned {summary}")
    return run
