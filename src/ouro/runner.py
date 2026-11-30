"""One task from start to finish: run it, check it, learn from it, commit the brain."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .brain import Brain
from .config import Settings
from .engine import Agent, Approver, EventSink, run_record
from .providers import Backend, BackendError
from .learn import credit_skills, learn_from_run, run_check


def do_task(task: str, workdir: Path, settings: Settings, brain: Brain, *, client: Any = None,
            check: str | None = None, approver: Approver | None = None,
            on_event: EventSink | None = None, learn: bool = True,
            task_backend: Backend | None = None, learn_backend: Backend | None = None) -> dict[str, Any]:
    """Returns the saved run record, with `learn_cost_usd` and `total_cost_usd` added.

    Costs are None when a model without a known price was used."""
    workdir = Path(workdir).resolve()
    agent = Agent(settings, brain, client=client, backend=task_backend, approver=approver, on_event=on_event)
    result = agent.run(task, workdir)
    run = run_record(result, workdir, settings.task_model)

    success: bool | None = None
    if check and result.status != "error":
        run["check"] = run_check(check, workdir)
        success = run["check"]["passed"]
        if on_event:
            on_event("check", run["check"])
    credit_skills(brain, run, success)

    learn_cost: float | None = 0.0
    if learn and result.status != "error":
        try:
            run["learned"], learn_cost = learn_from_run(client, settings, brain, run, backend=learn_backend)
        except BackendError as e:  # the task still counts; only the learning step is lost
            run["learn_error"] = str(e)
            if on_event:
                on_event("warning", {"text": f"Learning skipped: {e}"})
    run["learn_cost_usd"] = None if learn_cost is None else round(learn_cost, 6)
    known = run["cost_known"] and learn_cost is not None
    run["total_cost_usd"] = round(run["cost_usd"] + (learn_cost or 0.0), 6) if known else None
    brain.save_run(run)
    summary = ", ".join(run["learned"]) or "nothing new"
    brain.commit(f"run {run['id']}: learned {summary}")
    return run
