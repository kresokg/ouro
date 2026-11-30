"""Settings: where the brain lives, which models run, budgets and tool permissions.

Defaults work out of the box. Override them in ~/.ouro/config.yaml, for example:

    task_model: claude-opus-5-5
    max_usd_per_task: 0.50
    permissions:
      run_shell: allow
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field, fields
from pathlib import Path
from typing import Any

import yaml

DEFAULT_PERMISSIONS: dict[str, str] = {
    "read_file": "allow",
    "list_dir": "allow",
    "load_skill": "allow",
    "write_file": "ask",
    "edit_file": "ask",
    "run_shell": "ask",
    "fetch_url": "ask",
}
DECISIONS = {"allow", "ask", "deny"}


def default_home() -> Path:
    return Path(os.environ.get("OURO_HOME", "~/.ouro")).expanduser()


@dataclass
class Settings:
    home: Path = field(default_factory=default_home)
    task_model: str = "claude-sonnet-5-5"
    task_effort: str = "medium"
    learn_model: str = "claude-haiku-5-5"
    max_turns: int = 30
    max_usd_per_task: float = 1.00
    max_tokens_per_turn: int = 16000
    shell_timeout_s: int = 120
    permissions: dict[str, str] = field(default_factory=lambda: dict(DEFAULT_PERMISSIONS))

    @classmethod
    def load(cls, home: Path | None = None) -> "Settings":
        s = cls(home=home or default_home())
        path = s.home / "config.yaml"
        if path.exists():
            data: dict[str, Any] = yaml.safe_load(path.read_text()) or {}
            known = {f.name for f in fields(cls)} - {"home"}
            unknown = set(data) - known
            if unknown:
                raise ValueError(f"{path}: unknown settings {sorted(unknown)}")
            perms = data.pop("permissions", None) or {}
            for k, v in data.items():
                setattr(s, k, v)
            for tool, decision in perms.items():
                if decision not in DECISIONS:
                    raise ValueError(f"{path}: permission for {tool} must be allow, ask or deny")
                s.permissions[tool] = decision
        return s

    def decision_for(self, tool: str) -> str:
        return self.permissions.get(tool, "ask")
