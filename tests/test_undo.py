from ouro import cli
from ouro.brain import TRUSTED
from ouro.learn import mark_wrong, teach


def test_undo_reverses_the_last_change_step_by_step(brain):
    brain.save_skill("csv-totals", "Use when totalling.", "1. Sum it.")
    brain.commit("run r1: learned csv-totals")
    teach(brain, "Use uv, not pip")

    first = brain.undo()
    assert first["ok"] and first["undone"].startswith("teach:")
    assert not brain.notes("preference") and brain.get_skill("csv-totals")

    second = brain.undo()  # goes further back, never undoes the undo
    assert second["ok"] and second["undone"] == "run r1: learned csv-totals"
    assert brain.get_skill("csv-totals") is None

    third = brain.undo()  # only the brain's first commit is left
    assert not third["ok"] and "nothing to undo" in third["error"]


def test_undo_brings_back_a_forgotten_item(brain):
    note = brain.add_note("lesson", "pytest is missing; use unittest", status=TRUSTED)
    brain.commit("run r1: learned lesson")
    brain.forget(note.id)
    brain.commit(f"forget: {note.id}")
    assert brain.undo()["ok"]
    assert [n.id for n in brain.notes("lesson")] == [note.id]


def test_undo_after_wrong_restores_the_skill(brain):
    brain.save_skill("s", "Use when.", "body", status=TRUSTED, source_run="r1")
    brain.commit("run r1: learned s")
    run = {"id": "r1", "check": None, "skills_loaded": [], "feedback": None}
    mark_wrong(brain, run, "do it differently")
    assert brain.get_skill("s").status == "draft" and brain.notes("preference")
    assert brain.undo()["ok"]
    assert brain.get_skill("s").status == TRUSTED and not brain.notes("preference")


def test_undo_keeps_your_own_edits(brain):
    brain.save_skill("s", "Use when.", "body")
    brain.commit("run r1: learned s")
    teach(brain, "Use tabs")
    path = brain.home / "skills" / "s" / "SKILL.md"
    path.write_text(path.read_text().replace("body", "my better body"))  # a hand edit, not committed

    result = brain.undo()
    assert result["ok"] and result["undone"].startswith("teach:")  # the edit is saved, not undone
    assert "my better body" in path.read_text()
    log = brain._git("log", "--format=%s").stdout.splitlines()
    assert "edit: your changes" in log


def test_undo_refuses_cleanly_when_a_later_edit_conflicts(brain):
    brain.save_skill("s", "Use when.", "line one")
    brain.commit("run r1: learned s")
    path = brain.home / "skills" / "s" / "SKILL.md"
    path.write_text(path.read_text().replace("line one", "line one, edited by hand"))
    brain.commit("edit: your changes")
    result = brain.undo()
    assert not result["ok"] and "changed again later" in result["error"]
    assert "edited by hand" in path.read_text()
    assert not brain._git("status", "--porcelain").stdout.strip()  # nothing left half-done


def test_cli_undo(tmp_path, capsys):
    home = str(tmp_path / "b")
    assert cli.main(["--home", home, "teach", "write dates as YYYY-MM-DD"]) == 0
    assert cli.main(["--home", home, "undo"]) == 0
    out = capsys.readouterr().out
    assert "Undid: teach:" in out
    assert cli.main(["--home", home, "undo"]) == 1
    assert "nothing to undo" in capsys.readouterr().err
