import csv
import subprocess
from collections import defaultdict
from pathlib import Path

import pytest

from ouro.bench import check_command, format_report, load_tasks, prepare, run_bench
from tests.fakes import FakeClient, Response, Text, ToolUse, learned

TASKS = Path(__file__).resolve().parents[1] / "benchmarks" / "tasks"


def totals_csv(src: Path, key: str, amount: str) -> str:
    t = defaultdict(float)
    for row in csv.DictReader(src.open()):
        if row.get("status") != "cancelled":
            t[row[key]] += float(row[amount])
    rows = sorted(t.items(), key=lambda kv: -kv[1])
    return f"{key},total\n" + "".join(f"{k},{v:.2f}\n" for k, v in rows)


def test_every_task_is_well_formed():
    tasks = load_tasks(TASKS)
    assert {t["name"] for t in tasks} == {"rename-photos", "csv-summary", "fix-failing-test", "page-notes", "changelog"}
    for t in tasks:
        assert len(t["runs"]) == 2 and (t["dir"] / "check.py").exists()
        for r in t["runs"]:
            assert (t["dir"] / r["files"]).is_dir() and r["prompt"].strip()


@pytest.mark.parametrize("task", load_tasks(TASKS), ids=lambda t: t["name"])
def test_untouched_folders_fail_their_check(task, tmp_path):
    """A check that passes before the agent does anything would prove nothing."""
    for r in task["runs"]:
        wd = tmp_path / r["files"]
        prepare(task, r["files"], wd)
        assert not (wd / "_setup.py").exists()
        res = subprocess.run(check_command(task, r["files"]), shell=True, cwd=wd, capture_output=True)
        assert res.returncode != 0


def test_bench_reuses_the_skill_on_the_second_run(settings):
    src = TASKS / "csv-summary"
    client = FakeClient(
        task=[
            # run 1: three turns
            Response([ToolUse("read_file", {"path": "sales.csv"})], "tool_use"),
            Response([ToolUse("write_file", {"path": "summary.csv",
                                             "content": totals_csv(src / "a" / "sales.csv", "region", "amount")})], "tool_use"),
            Response([Text("Wrote summary.csv")], "end_turn"),
            # run 2: loads the skill, then writes the answer
            Response([ToolUse("load_skill", {"name": "csv-group-totals"}),
                      ToolUse("write_file", {"path": "country_totals.csv",
                                             "content": totals_csv(src / "b" / "orders.csv", "country", "amount_eur")},
                              id="toolu_2")], "tool_use"),
            Response([Text("Done")], "end_turn"),
            # control: the same version-2 task with an empty brain takes three turns again
            Response([ToolUse("read_file", {"path": "orders.csv"})], "tool_use"),
            Response([ToolUse("write_file", {"path": "country_totals.csv",
                                             "content": totals_csv(src / "b" / "orders.csv", "country", "amount_eur")})],
                     "tool_use"),
            Response([Text("Done")], "end_turn"),
        ],
        learn=[learned(name="csv-group-totals"), learned(action="none")],
    )
    report = run_bench(client, settings, TASKS, only=["csv-summary"])
    first, second = report["tasks"][0]["runs"]
    control = report["tasks"][0]["control"]
    assert control["passed"] and control["skills_loaded"] == [] and control["turns"] == 3
    assert first["passed"] and second["passed"]
    assert second["skills_loaded"] == ["csv-group-totals"]
    s = report["summary"]
    assert (s["first_turns"], s["second_turns"], s["second_used_skill"]) == (3, 2, 1)
    assert s["turns_change_pct"] < 0
    assert s["control_passed"] == 1 and s["learned_vs_control_turns_pct"] < 0
    # the control run learned nothing: only two learning calls were scripted and both were used
    assert not client.learn_responses
    text = format_report(report)
    assert "empty brain 1/1" in text and "vs empty brain" in text
    assert "csv-summary" in text and "1/1 second runs loaded a learned skill" in text
    # the bench never touches the user's own brain
    assert not settings.home.exists()


def test_bench_without_control(settings):
    src = TASKS / "csv-summary"
    client = FakeClient(task=[
        Response([ToolUse("write_file", {"path": "summary.csv",
                                         "content": totals_csv(src / "a" / "sales.csv", "region", "amount")})], "tool_use"),
        Response([Text("ok")], "end_turn"),
        Response([ToolUse("write_file", {"path": "country_totals.csv",
                                         "content": totals_csv(src / "b" / "orders.csv", "country", "amount_eur")})],
                 "tool_use"),
        Response([Text("ok")], "end_turn"),
    ], learn=[learned(action="none"), learned(action="none")])
    report = run_bench(client, settings, TASKS, only=["csv-summary"], control=False)
    assert "control" not in report["tasks"][0] and "control_tasks" not in report["summary"]
    assert "empty brain" not in format_report(report)
