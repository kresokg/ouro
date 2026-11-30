import yaml

from ouro.brain import DRAFT, TRUSTED, Brain, slugify


def test_skill_file_is_standard_skill_md(brain):
    brain.save_skill("CSV Totals!", "Use when totalling a CSV.", "1. Read it.\n2. Sum it.")
    text = (brain.home / "skills" / "csv-totals" / "SKILL.md").read_text()
    head = yaml.safe_load(text.split("---")[1])
    # Claude Code reads name and description; ouro's own fields stay under metadata.
    assert head["name"] == "csv-totals"
    assert head["description"] == "Use when totalling a CSV."
    assert head["metadata"]["ouro_status"] == DRAFT
    assert "2. Sum it." in text


def test_update_keeps_counters_and_bumps_version(brain):
    brain.save_skill("s", "d", "v1")
    brain.record_use("s", True)
    skill = brain.save_skill("s", "d2", "v2")
    assert (skill.version, skill.uses, skill.wins, skill.body) == (2, 1, 1, "v2")


def test_success_promotes_draft_but_not_untrusted(brain):
    brain.save_skill("a", "d", "b")
    brain.save_skill("web", "d", "b", untrusted=True)
    assert brain.record_use("a", True).status == TRUSTED
    assert brain.record_use("web", True).status == DRAFT
    assert brain.record_use("a", False).losses == 1


def test_skill_files_stay_inside_the_skill_folder(brain):
    brain.save_skill("s", "d", "b", files=[{"path": "run.py", "content": "print(1)"},
                                           {"path": "../../evil.py", "content": "x"},
                                           {"path": "SKILL.md", "content": "overwrite"}])
    assert brain.skill_files("s") == ["run.py"]
    assert not (brain.home / "evil.py").exists()
    assert "overwrite" not in (brain.home / "skills" / "s" / "SKILL.md").read_text()


def test_notes_dedupe_and_ids(brain):
    n1 = brain.add_note("lesson", "The API wants ISO dates.")
    assert brain.add_note("lesson", "the api wants iso dates") is None
    n2 = brain.add_note("preference", "Use uv, not pip", status=TRUSTED)
    assert n1.id.startswith("l-") and n2.id.startswith("p-")
    assert [n.text for n in brain.notes("preference")] == ["Use uv, not pip"]


def test_trust_forget_and_git_history(brain):
    brain.save_skill("s", "d", "b", source_run="r1")
    note = brain.add_note("lesson", "x", source_run="r1")
    assert sorted(brain.items_from_run("r1")) == sorted(["s", note.id])
    assert brain.set_trusted(note.id) and brain.notes("lesson")[0].status == TRUSTED
    assert brain.commit("learned s")
    assert brain.forget("s") and brain.get_skill("s") is None
    assert not brain.forget("nope")
    log = brain._git("log", "--format=%s").stdout
    assert "learned s" in log


def test_runs_round_trip(brain):
    brain.save_run({"id": "20260101-000000-aaaa", "task": "one"})
    brain.save_run({"id": "20260102-000000-bbbb", "task": "two"})
    assert brain.load_run()["task"] == "two"
    assert brain.load_run("20260101-000000-aaaa")["task"] == "one"
    assert brain.load_run("missing") is None


def test_runs_are_not_committed(brain):
    assert "runs/" in (brain.home / ".gitignore").read_text()


def test_slugify():
    assert slugify("  Rename Photos by Date! ") == "rename-photos-by-date"
    assert slugify("!!!") == "item"


def test_reopen_existing_brain(settings):
    Brain(settings.home).ensure().save_skill("s", "d", "b")
    assert Brain(settings.home).ensure().get_skill("s").body == "b"
