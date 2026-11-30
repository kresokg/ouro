"""`ouro bench`: the proof that ouro learns.

Each demo task has two versions with different inputs. With a fresh, empty brain, ouro
does the first version, learns from it, then does the second. If learning works, the second
run uses the saved skill and needs fewer turns and less money. A hidden check script (never
copied into the agent's folder) decides whether each run really succeeded.

A task folder holds task.yaml, a check.py, and one folder of starting files per version:

    name: csv-summary
    runs:
      - {prompt: "...", files: a}
      - {prompt: "...", files: b}
"""

from __future__ import annotations

import dataclasses
import datetime as _dt
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

import yaml

from .brain import Brain
from .config import Settings
from .engine import EventSink
from .runner import do_task

SETUP_SCRIPT = "_setup.py"  # optional, runs in the fresh folder and is then deleted


def load_tasks(tasks_dir: Path, only: list[str] | None = None) -> list[dict[str, Any]]:
    tasks = []
    for f in sorted(Path(tasks_dir).glob("*/task.yaml")):
        spec = yaml.safe_load(f.read_text())
        spec["dir"] = f.parent
        if not only or spec["name"] in only:
            tasks.append(spec)
    return tasks


def prepare(task: dict[str, Any], files: str, workdir: Path) -> None:
    shutil.copytree(task["dir"] / files, workdir)
    setup = workdir / SETUP_SCRIPT
    if setup.exists():
        subprocess.run([sys.executable, str(setup)], cwd=workdir, check=True, capture_output=True)
        setup.unlink()


def check_command(task: dict[str, Any], files: str) -> str:
    return f'"{sys.executable}" "{task["dir"] / "check.py"}" {files}'


def _row(label: str, run: dict[str, Any]) -> dict[str, Any]:
    return {
        "run": label,
        "status": run["status"],
        "passed": bool(run["check"] and run["check"]["passed"]),
        "turns": run["turns"],
        "task_cost_usd": run["cost_usd"],
        "learn_cost_usd": run["learn_cost_usd"] or 0.0,
        "cost_known": bool(run.get("cost_known", True)) and run["learn_cost_usd"] is not None,
        "skills_loaded": run["skills_loaded"],
        "learned": run["learned"],
        "error": run["error"],
    }


def run_bench(client: Any, settings: Settings, tasks_dir: Path, *, only: list[str] | None = None,
              keep: bool = False, control: bool = True, on_event: EventSink | None = None,
              task_backend: Any = None, learn_backend: Any = None) -> dict[str, Any]:
    """Run each task's first version, learn, then its second version with what was learned.

    With `control`, the second version also runs with an empty brain and no learning, so you
    can see how much of any gain came from the learned skills and not from luck."""
    root = Path(tempfile.mkdtemp(prefix="ouro-bench-"))
    # A fresh brain, and every tool allowed: the agent only touches throwaway folders.
    bench_settings = dataclasses.replace(
        settings, home=root / "brain", permissions={k: "allow" for k in settings.permissions})
    brain = Brain(bench_settings.home).ensure()
    report: dict[str, Any] = {
        "started": _dt.datetime.now().replace(microsecond=0).isoformat(),
        "model": settings.task_model,
        "learn_model": settings.learn_model,
        "control": control,
        "tasks": [],
    }
    backends = {"client": client, "task_backend": task_backend}
    try:
        for task in load_tasks(tasks_dir, only):
            rows = []
            for i, r in enumerate(task["runs"]):
                workdir = root / task["name"] / f"run{i + 1}"
                prepare(task, r["files"], workdir)
                run = do_task(r["prompt"], workdir, bench_settings, brain, check=check_command(task, r["files"]),
                              on_event=on_event, learn_backend=learn_backend, **backends)
                rows.append(_row(str(i + 1), run))
            entry: dict[str, Any] = {"name": task["name"], "runs": rows}
            if control and len(task["runs"]) >= 2:
                r = task["runs"][1]
                workdir = root / task["name"] / "control"
                prepare(task, r["files"], workdir)
                empty = dataclasses.replace(bench_settings, home=root / f"control-brain-{task['name']}")
                run = do_task(r["prompt"], workdir, empty, Brain(empty.home).ensure(), learn=False,
                              check=check_command(task, r["files"]), on_event=on_event, **backends)
                entry["control"] = _row("control", run)
            report["tasks"].append(entry)
    finally:
        if keep:
            report["kept"] = str(root)
        else:
            shutil.rmtree(root, ignore_errors=True)
    report["summary"] = summarize(report)
    return report


def summarize(report: dict[str, Any]) -> dict[str, Any]:
    paired = [t for t in report["tasks"] if len(t["runs"]) >= 2]
    firsts = [t["runs"][0] for t in paired]
    seconds = [t["runs"][1] for t in paired]
    controls = [t["control"] for t in paired if t.get("control")]

    def total(rows: list[dict[str, Any]], key: str) -> float:
        return sum(r[key] for r in rows)

    def change(a: float, b: float) -> float | None:
        return None if not a else round((b - a) / a * 100, 1)

    every = firsts + seconds + controls
    out = {
        "tasks": len(firsts),
        "cost_known": all(r.get("cost_known", True) for r in every),
        "first_passed": sum(r["passed"] for r in firsts),
        "second_passed": sum(r["passed"] for r in seconds),
        "second_used_skill": sum(bool(r["skills_loaded"]) for r in seconds),
        "first_turns": total(firsts, "turns"),
        "second_turns": total(seconds, "turns"),
        "turns_change_pct": change(total(firsts, "turns"), total(seconds, "turns")),
        "first_cost_usd": round(total(firsts, "task_cost_usd"), 4),
        "second_cost_usd": round(total(seconds, "task_cost_usd"), 4),
        "cost_change_pct": change(total(firsts, "task_cost_usd"), total(seconds, "task_cost_usd")),
        "learn_cost_usd": round(total(firsts + seconds, "learn_cost_usd"), 4),
    }
    if controls:
        out.update({
            "control_tasks": len(controls),
            "control_passed": sum(r["passed"] for r in controls),
            "control_turns": total(controls, "turns"),
            "control_cost_usd": round(total(controls, "task_cost_usd"), 4),
            # the fair comparison: same version-2 task, learned brain vs empty brain
            "learned_vs_control_turns_pct": change(total(controls, "turns"), total(seconds, "turns")),
            "learned_vs_control_cost_pct": change(total(controls, "task_cost_usd"), total(seconds, "task_cost_usd")),
        })
    return out


def format_report(report: dict[str, Any]) -> str:
    s = report["summary"]
    has_control = "control_tasks" in s
    money = (lambda v: f"${v:.3f}") if s.get("cost_known", True) else (lambda v: "$?")
    lines = [f"ouro bench  model {report['model']}, learning {report['learn_model']}", ""]
    head = f"{'task':<22}{'run 1':>20}{'run 2 (learned)':>20}"
    if has_control:
        head += f"{'run 2 (empty brain)':>22}"
    lines.append(head + "  skill used on run 2")

    def cell(r: dict[str, Any] | None) -> str:
        if not r:
            return "-"
        return f"{'pass' if r['passed'] else 'FAIL'} {r['turns']:>2}t {money(r['task_cost_usd'])}"

    for t in report["tasks"]:
        runs = t["runs"]
        line = f"{t['name']:<22}{cell(runs[0] if runs else None):>20}{cell(runs[1] if len(runs) > 1 else None):>20}"
        if has_control:
            line += f"{cell(t.get('control')):>22}"
        used = ", ".join(runs[1]["skills_loaded"]) if len(runs) > 1 else ""
        lines.append(f"{line}  {used or 'none'}")

    def pct(v: float | None) -> str:
        return "n/a" if v is None else f"{v:+.0f}%"

    lines += [
        "",
        f"passed:      run 1 {s['first_passed']}/{s['tasks']}, run 2 {s['second_passed']}/{s['tasks']}"
        + (f", empty brain {s['control_passed']}/{s['control_tasks']}" if has_control else ""),
        f"skill reuse: {s['second_used_skill']}/{s['tasks']} second runs loaded a learned skill",
        f"turns:       {s['first_turns']:.0f} -> {s['second_turns']:.0f} ({pct(s['turns_change_pct'])})",
        f"task cost:   {money(s['first_cost_usd'])} -> {money(s['second_cost_usd'])} ({pct(s['cost_change_pct'])})",
        f"learning:    {money(s['learn_cost_usd'])} in total",
    ]
    if has_control:
        lines.append(f"vs empty brain on the same tasks: turns {s['control_turns']:.0f} -> {s['second_turns']:.0f} "
                     f"({pct(s['learned_vs_control_turns_pct'])}), cost "
                     f"{money(s['control_cost_usd'])} -> {money(s['second_cost_usd'])} "
                     f"({pct(s['learned_vs_control_cost_pct'])})")
    if not s.get("cost_known", True):
        lines.append("Costs are unknown for this model: add its price under prices: in config.yaml.")
    return "\n".join(lines)
