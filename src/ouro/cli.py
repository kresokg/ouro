"""ouro command line. `ouro "do something"` runs a task; the other commands look after the brain."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from . import __version__
from .brain import Brain
from .config import Settings

COMMANDS = {"run", "good", "wrong", "teach", "learned", "show", "approve", "forget", "undo", "last", "bench", "init"}


def _client() -> Any:
    import anthropic

    return anthropic.Anthropic()


def _client_for(s: Settings, *specs: str) -> Any:
    """An Anthropic client only when a Claude model is in use, so other providers need no Claude key."""
    from .providers import ANTHROPIC, resolve

    return _client() if any(resolve(sp, s.providers).kind == ANTHROPIC for sp in specs) else None


def _apply_models(a: argparse.Namespace, s: Settings) -> None:
    if getattr(a, "model", None):
        s.task_model = a.model
    if getattr(a, "learn_model", None):
        s.learn_model = a.learn_model


def _brain(settings: Settings) -> Brain:
    return Brain(settings.home).ensure()


def _money(v: float | None) -> str:
    return "cost unknown" if v is None else f"${v:.4f}"


def _short(args: dict[str, Any]) -> str:
    text = json.dumps(args, ensure_ascii=False)
    return text if len(text) <= 120 else text[:117] + "..."


def _printer(verbose: bool):
    def on_event(kind: str, data: dict[str, Any]) -> None:
        if kind == "tool_call":
            mark = "" if data["decision"] == "allow" else "  [not allowed]"
            print(f"  -> {data['name']} {_short(data['input'])}{mark}", file=sys.stderr)
        elif kind == "tool_result" and verbose:
            print("     " + str(data["output"])[:300].replace("\n", "\n     "), file=sys.stderr)
        elif kind == "warning":
            print(f"  ! {data['text']}", file=sys.stderr)
        elif kind == "check":
            print(f"  check `{data['command']}`: {'passed' if data['passed'] else 'FAILED'}", file=sys.stderr)
    return on_event


def _approver(always_yes: bool):
    remembered: set[str] = set()

    def approve(name: str, args: dict[str, Any]) -> bool:
        if always_yes or name in remembered:
            return True
        if not sys.stdin.isatty():
            return False
        answer = input(f"  allow {name} {_short(args)}? [y/N/a=always this run] ").strip().lower()
        if answer == "a":
            remembered.add(name)
        return answer in ("y", "yes", "a")
    return approve


# ------------------------------------------------------------------- commands

def cmd_run(a: argparse.Namespace, s: Settings) -> int:
    from .runner import do_task

    _apply_models(a, s)
    brain = _brain(s)
    run = do_task(" ".join(a.task), Path(a.dir), s, brain, client=_client_for(s, s.task_model, s.learn_model),
                  check=a.check,
                  approver=_approver(a.yes), on_event=_printer(a.verbose), learn=not a.no_learn)
    if run["error"]:
        print(f"error: {run['error']}", file=sys.stderr)
        return 1
    print(run["final_text"])
    used = ", ".join(run["skills_loaded"]) or "none"
    learned = ", ".join(run["learned"]) or "nothing new"
    print(f"\n[{run['status']} in {run['turns']} turns, {_money(run.get('total_cost_usd'))} | "
          f"skills used: {used} | learned: {learned} | run {run['id']}]", file=sys.stderr)
    if run["check"] is None and run["status"] == "done":
        print("Tell me how it went: `ouro good` or `ouro wrong \"what to do instead\"`.", file=sys.stderr)
    return 0 if run["status"] == "done" and (run["check"] is None or run["check"]["passed"]) else 2


def _load_run(brain: Brain, run_id: str | None) -> dict[str, Any]:
    run = brain.load_run(run_id)
    if not run:
        raise SystemExit(f"no run {'named ' + run_id if run_id else 'yet'}")
    return run


def cmd_good(a: argparse.Namespace, s: Settings) -> int:
    from .learn import mark_good

    brain = _brain(s)
    run = _load_run(brain, a.run)
    ids, cost = mark_good(_client_for(s, s.learn_model), s, brain, run)
    print(f"Thanks. Trusted from run {run['id']}: {', '.join(ids) or 'nothing new to save'}"
          + (f" ({_money(cost)})" if cost != 0.0 else ""))
    return 0


def cmd_wrong(a: argparse.Namespace, s: Settings) -> int:
    from .learn import mark_wrong

    brain = _brain(s)
    run = _load_run(brain, a.run)
    saved = mark_wrong(brain, run, " ".join(a.correction) or None)
    print(f"Noted. Skills from run {run['id']} are back to draft."
          + (f" New rule: {saved[0]}" if saved else ""))
    return 0


def cmd_teach(a: argparse.Namespace, s: Settings) -> int:
    from .learn import teach

    note_id = teach(_brain(s), " ".join(a.text))
    print(f"Learned rule {note_id}." if note_id else "I already know that.")
    return 0


def cmd_learned(a: argparse.Namespace, s: Settings) -> int:
    brain = _brain(s)
    skills, prefs, lessons = brain.skills(), brain.notes("preference"), brain.notes("lesson")
    if not (skills or prefs or lessons):
        print("Nothing learned yet. Run a task: ouro \"...\"")
        return 0

    def flag(status: str, untrusted: bool) -> str:
        return "untrusted, needs approval" if untrusted else status

    if skills:
        print("Skills")
        for sk in skills:
            print(f"  {sk.name}  [{flag(sk.status, sk.untrusted)}, used {sk.uses}x, won {sk.wins}, lost {sk.losses}]")
            print(f"      {sk.description}")
    for title, notes in (("Preferences", prefs), ("Lessons", lessons)):
        if notes:
            print(title)
            for n in notes:
                print(f"  {n.id}  [{flag(n.status, n.untrusted)}]  {n.text}")
    return 0


def cmd_show(a: argparse.Namespace, s: Settings) -> int:
    brain = _brain(s)
    skill = brain.get_skill(a.id)
    if skill and skill.name == a.id:
        print((brain.home / "skills" / skill.name / "SKILL.md").read_text())
        for f in brain.skill_files(skill.name):
            print(f"[file] {f}")
        return 0
    note = next((n for n in brain.notes() if n.id == a.id), None)
    if note:
        print(f"{note.kind} {note.id} [{note.status}]\n{note.text}")
        return 0
    print(f"nothing named {a.id}", file=sys.stderr)
    return 1


def cmd_approve(a: argparse.Namespace, s: Settings) -> int:
    brain = _brain(s)
    if not brain.set_trusted(a.id):
        print(f"nothing named {a.id}", file=sys.stderr)
        return 1
    brain.commit(f"approve: {a.id}")
    print(f"{a.id} is now trusted.")
    return 0


def cmd_forget(a: argparse.Namespace, s: Settings) -> int:
    brain = _brain(s)
    if not brain.forget(a.id):
        print(f"nothing named {a.id}", file=sys.stderr)
        return 1
    brain.commit(f"forget: {a.id}")
    print(f"Forgot {a.id}. (It is still in the brain's git history.)")
    return 0


def cmd_undo(a: argparse.Namespace, s: Settings) -> int:
    result = _brain(s).undo()
    if not result["ok"]:
        print(f"Can't undo: {result['error']}", file=sys.stderr)
        return 1
    n = len(result["files"])
    print(f"Undid: {result['undone']} ({n} file{'s' if n != 1 else ''}). Run `ouro undo` again to go further back.")
    return 0


def cmd_last(a: argparse.Namespace, s: Settings) -> int:
    run = _load_run(_brain(s), None)
    check = run["check"]
    print(f"run {run['id']}: {run['task']}")
    print(f"  {run['status']} in {run['turns']} turns, {_money(run.get('total_cost_usd', run['cost_usd']))}, "
          f"model {run.get('model', '?')}")
    print(f"  skills used: {', '.join(run['skills_loaded']) or 'none'}")
    print(f"  check: {'none' if check is None else ('passed' if check['passed'] else 'failed')}")
    print(f"  learned: {', '.join(run['learned']) or 'nothing'}   feedback: {run['feedback'] or 'none'}")
    return 0


def cmd_bench(a: argparse.Namespace, s: Settings) -> int:
    from .bench import format_report, run_bench

    _apply_models(a, s)
    report = run_bench(_client_for(s, s.task_model, s.learn_model), s, Path(a.tasks_dir), only=a.only,
                       keep=a.keep, control=not a.no_control, on_event=_printer(a.verbose) if a.verbose else None)
    print(format_report(report))
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"bench-{report['started'].replace(':', '')}.json"
    path.write_text(json.dumps(report, indent=2))
    print(f"\nFull results: {path}")
    return 0


def cmd_init(a: argparse.Namespace, s: Settings) -> int:
    brain = _brain(s)
    print(f"Brain ready at {brain.home}")
    return 0


# ---------------------------------------------------------------------- parser

def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="ouro", description="An AI agent that learns from every task.")
    p.add_argument("--version", action="version", version=f"ouro {__version__}")
    p.add_argument("--home", help="brain folder (default ~/.ouro or $OURO_HOME)")
    sub = p.add_subparsers(dest="cmd", required=True)

    r = sub.add_parser("run", help="do a task, then learn from it")
    r.add_argument("task", nargs="+")
    r.add_argument("--check", help="command that proves success, e.g. 'pytest -q'")
    r.add_argument("--dir", default=".", help="working folder (default: current folder)")
    r.add_argument("--yes", "-y", action="store_true", help="allow every tool without asking")
    r.add_argument("--no-learn", action="store_true", help="don't save anything from this run")
    r.add_argument("--model", "-m", help="model for this task, e.g. ollama/qwen3:8b or openai/<model>")
    r.add_argument("--learn-model", help="model that writes skills and lessons")
    r.add_argument("--verbose", "-v", action="store_true")
    r.set_defaults(fn=cmd_run)

    g = sub.add_parser("good", help="the last task (or RUN) went well: learn from it")
    g.add_argument("run", nargs="?")
    g.set_defaults(fn=cmd_good)

    w = sub.add_parser("wrong", help="the last task went wrong; optionally say what to do instead")
    w.add_argument("correction", nargs="*")
    w.add_argument("--run")
    w.set_defaults(fn=cmd_wrong)

    t = sub.add_parser("teach", help="add a rule directly, e.g. ouro teach \"use uv, not pip\"")
    t.add_argument("text", nargs="+")
    t.set_defaults(fn=cmd_teach)

    sub.add_parser("learned", help="list skills, preferences and lessons").set_defaults(fn=cmd_learned)
    for name, fn, help_ in (("show", cmd_show, "print one skill or note"),
                            ("approve", cmd_approve, "trust a draft or untrusted item"),
                            ("forget", cmd_forget, "remove one item")):
        sp = sub.add_parser(name, help=help_)
        sp.add_argument("id")
        sp.set_defaults(fn=fn)
    sub.add_parser("undo", help="reverse the last change to what ouro knows (repeat to go further back)"
                   ).set_defaults(fn=cmd_undo)
    sub.add_parser("last", help="summary of the last run").set_defaults(fn=cmd_last)

    b = sub.add_parser("bench", help="prove learning: run each demo task twice with a fresh brain, plus an empty-brain control")
    b.add_argument("--tasks-dir", default=str(Path(__file__).resolve().parents[2] / "benchmarks" / "tasks"))
    b.add_argument("--only", nargs="*", help="task names to run")
    b.add_argument("--keep", action="store_true", help="keep the temporary brain and folders")
    b.add_argument("--out", default="bench-results")
    b.add_argument("--model", "-m", help="model to test, e.g. ollama/qwen3:8b")
    b.add_argument("--learn-model", help="model that writes skills and lessons")
    b.add_argument("--no-control", action="store_true",
                   help="skip the empty-brain control runs (cheaper, but less proof)")
    b.add_argument("--verbose", "-v", action="store_true")
    b.set_defaults(fn=cmd_bench)

    sub.add_parser("init", help="create the brain folder").set_defaults(fn=cmd_init)
    return p


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    # `ouro "do something"` is short for `ouro run "do something"`.
    i = 0
    while i < len(argv):
        if argv[i] == "--home":
            i += 2
            continue
        if not argv[i].startswith("-"):
            if argv[i] not in COMMANDS:
                argv.insert(i, "run")
            break
        i += 1
    args = build_parser().parse_args(argv)
    try:
        settings = Settings.load(Path(args.home).expanduser() if args.home else None)
        return args.fn(args, settings) or 0
    except ValueError as e:  # bad config or an unknown model name
        print(f"error: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
