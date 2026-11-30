import json

import ouro.cli as cli
from tests.fakes import FakeClient, Response, Text, learned


def run(capsys, *argv):
    code = cli.main(list(argv))
    out = capsys.readouterr()
    return code, out.out, out.err


def test_shortcut_runs_a_task(tmp_path, capsys, monkeypatch):
    fake = FakeClient(task=[Response([Text("All done.")], "end_turn")], learn=[learned(name="greet")])
    monkeypatch.setattr(cli, "_client", lambda: fake)
    home = tmp_path / "brain"
    code, out, err = run(capsys, "--home", str(home), "say", "hello", "--dir", str(tmp_path))
    assert code == 0 and "All done." in out
    assert "learned: greet" in err and "ouro good" in err

    code, out, _ = run(capsys, "--home", str(home), "learned")
    assert "greet" in out and "draft" in out

    fake2 = FakeClient()
    monkeypatch.setattr(cli, "_client", lambda: fake2)
    code, out, _ = run(capsys, "--home", str(home), "good")
    assert "greet" in out
    code, out, _ = run(capsys, "--home", str(home), "last")
    assert "feedback: good" in out


def test_teach_show_approve_forget(tmp_path, capsys):
    home = str(tmp_path / "brain")
    _, out, _ = run(capsys, "--home", home, "teach", "use", "uv")
    note_id = out.split()[2].rstrip(".")
    _, out, _ = run(capsys, "--home", home, "show", note_id)
    assert "use uv" in out and "trusted" in out
    assert run(capsys, "--home", home, "approve", note_id)[0] == 0
    assert run(capsys, "--home", home, "forget", note_id)[0] == 0
    assert run(capsys, "--home", home, "forget", note_id)[0] == 1
    _, out, _ = run(capsys, "--home", home, "learned")
    assert "Nothing learned yet" in out


def test_config_file_overrides(tmp_path, capsys):
    from ouro.config import Settings

    home = tmp_path / "brain"
    home.mkdir()
    (home / "config.yaml").write_text("task_model: claude-opus-5-5\npermissions:\n  run_shell: allow\n")
    s = Settings.load(home)
    assert s.task_model == "claude-opus-5-5" and s.decision_for("run_shell") == "allow"
    assert s.decision_for("write_file") == "ask"
    (home / "config.yaml").write_text("tsk_model: typo\n")
    try:
        Settings.load(home)
    except ValueError as e:
        assert "tsk_model" in str(e)
    else:
        raise AssertionError("unknown setting should fail")
