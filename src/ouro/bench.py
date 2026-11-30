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


def run_bench(client: Any, settings: Settings, tasks_dir: Path, *, only: list[str] | None = None,
              keep: bool = False, on_event: EventSink | None = None) -> dict[str, Any]:
    root = Path(tempfile.mkdtemp(prefix="ouro-bench-"))
    # A fresh brain, and every tool allowed: the agent only touches throwaway folders.
    bench_settings = dataclasses.replace(
        settings, home=root / "brain", permissions={k: "allow" for k in settings.permissions})
    brain = Brain(bench_settings.home).ensure()
    report: dict[str, Any] = {
        "started": _dt.datetime.now().replace(microsecond=0).isoformat(),
        "model": settings.task_model,
        "learn_model": settings.learn_model,
        "tasks": [],
    }
    try:
        for task in load_tasks(tasks_dir, only):
            rows = []
            for i, r in enumerate(task["runs"]):
                workdir = root / task["name"] / f"run{i + 1}"
                prepare(task, r["files"], workdir)
                run = do_task(r["prompt"], workdir, bench_settings, brain, client=client,
                              check=check_command(task, r["files"]), on_event=on_event)
                rows.append({
                    "run": i + 1,
                    "status": run["status"],
                    "passed": bool(run["check"] and run["check"]["passed"]),
                    "turns": run["turns"],
                    "task_cost_usd": run["cost_usd"],
                    "learn_cost_usd": run["learn_cost_usd"],
                    "skills_loaded": run["skills_loaded"],
                    "learned": run["learned"],
                    "error": run["error"],
                })
            report["tasks"].append({"name": task["name"], "runs": rows})
    finally:
        if keep:
            report["kept"] = str(root)
        else:
            shutil.rmtree(root, ignore_errors=True)
    report["summary"] = summarize(report)
    return report


def summarize(report: dict[str, Any]) -> dict[str, Any]:
    firsts = [t["runs"][0] for t in report["tasks"] if len(t["runs"]) >= 2]
    seconds = [t["runs"][1] for t in report["tasks"] if len(t["runs"]) >= 2]

    def total(rows: list[dict[str, Any]], key: str) -> float:
        return sum(r[key] for r in rows)

    def change(a: float, b: float) -> float | None:
        return None if not a else round((b - a) / a * 100, 1)

    return {
        "tasks": len(firsts),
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


def format_report(report: dict[str, Any]) -> str:
    lines = [f"ouro bench  model {report['model']}, learning {report['learn_model']}", ""]
    lines.append(f"{'task':<22}{'run 1':>22}{'run 2':>22}  skill used on run 2")
    for t in report["tasks"]:
        cells = []
        for r in t["runs"][:2]:
            ok = "pass" if r["passed"] else "FAIL"
            cells.append(f"{ok} {r['turns']:>2}t ${r['task_cost_usd']:.3f}")
        while len(cells) < 2:
            cells.append("-")
        used = ", ".join(t["runs"][1]["skills_loaded"]) if len(t["runs"]) > 1 else ""
        lines.append(f"{t['name']:<22}{cells[0]:>22}{cells[1]:>22}  {used or 'none'}")
    s = report["summary"]

    def pct(v: float | None) -> str:
        return "n/a" if v is None else f"{v:+.0f}%"

    lines += [
        "",
        f"passed:      run 1 {s['first_passed']}/{s['tasks']}, run 2 {s['second_passed']}/{s['tasks']}",
        f"skill reuse: {s['second_used_skill']}/{s['tasks']} second runs loaded a learned skill",
        f"turns:       {s['first_turns']:.0f} -> {s['second_turns']:.0f} ({pct(s['turns_change_pct'])})",
        f"task cost:   ${s['first_cost_usd']:.3f} -> ${s['second_cost_usd']:.3f} ({pct(s['cost_change_pct'])})",
        f"learning:    ${s['learn_cost_usd']:.3f} in total",
    ]
    return "\n".join(lines)
