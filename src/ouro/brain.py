"""The brain: everything ouro has learned, as plain files in a git repo (default ~/.ouro).

    skills/<name>/SKILL.md      a recipe in the standard SKILL.md format, plus optional scripts
    lessons/<id>.md             one-line pitfalls and facts
    preferences/<id>.md         rules from you ("use uv, not pip")
    runs/<run-id>.json          a redacted log of every task (not in git)

ouro's own bookkeeping (status, use counts, where an item came from) sits in the
frontmatter. For skills it lives under `metadata:`, so Claude Code can read the same files.
"""

from __future__ import annotations

import datetime as _dt
import json
import re
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

DRAFT, TRUSTED = "draft", "trusted"
UNDO_PREFIX = "undo:"
EDIT_PREFIX = "edit:"
NOTE_KINDS = ("lesson", "preference")
_FRONTMATTER = re.compile(r"\A---\n(.*?)\n---\n?(.*)\Z", re.S)


def slugify(text: str, max_len: int = 48) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return (slug[:max_len].rstrip("-")) or "item"


def _now() -> str:
    return _dt.datetime.now(_dt.timezone.utc).replace(microsecond=0).isoformat()


def _read_frontmatter(path: Path) -> tuple[dict[str, Any], str]:
    m = _FRONTMATTER.match(path.read_text(encoding="utf-8"))
    if not m:
        return {}, path.read_text(encoding="utf-8")
    return yaml.safe_load(m.group(1)) or {}, m.group(2).strip()


def _write_frontmatter(path: Path, meta: dict[str, Any], body: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    head = yaml.safe_dump(meta, sort_keys=False, allow_unicode=True).strip()
    path.write_text(f"---\n{head}\n---\n\n{body.strip()}\n", encoding="utf-8")


@dataclass
class Skill:
    name: str
    description: str
    body: str
    status: str = DRAFT
    scope: str = "global"
    uses: int = 0
    wins: int = 0
    losses: int = 0
    untrusted: bool = False
    source_run: str = ""
    created: str = field(default_factory=_now)
    updated: str = field(default_factory=_now)
    version: int = 1
    learned_by: str = ""  # the model that wrote this version, so you can judge it

    @property
    def id(self) -> str:
        return self.name

    def meta(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "metadata": {
                "ouro_status": self.status,
                "ouro_scope": self.scope,
                "ouro_uses": self.uses,
                "ouro_wins": self.wins,
                "ouro_losses": self.losses,
                "ouro_untrusted": self.untrusted,
                "ouro_source_run": self.source_run,
                "ouro_created": self.created,
                "ouro_updated": self.updated,
                "ouro_version": self.version,
                "ouro_learned_by": self.learned_by,
            },
        }

    @classmethod
    def from_file(cls, path: Path) -> "Skill":
        meta, body = _read_frontmatter(path)
        md = meta.get("metadata") or {}
        return cls(
            name=meta.get("name") or path.parent.name,
            description=meta.get("description", ""),
            body=body,
            status=md.get("ouro_status", DRAFT),
            scope=md.get("ouro_scope", "global"),
            uses=int(md.get("ouro_uses", 0)),
            wins=int(md.get("ouro_wins", 0)),
            losses=int(md.get("ouro_losses", 0)),
            untrusted=bool(md.get("ouro_untrusted", False)),
            source_run=md.get("ouro_source_run", ""),
            created=md.get("ouro_created", _now()),
            updated=md.get("ouro_updated", _now()),
            version=int(md.get("ouro_version", 1)),
            learned_by=str(md.get("ouro_learned_by", "") or ""),
        )


@dataclass
class Note:
    """A lesson or a preference: one short line of knowledge."""

    id: str
    kind: str
    text: str
    status: str = DRAFT
    untrusted: bool = False
    source_run: str = ""
    created: str = field(default_factory=_now)

    def meta(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "kind": self.kind,
            "status": self.status,
            "untrusted": self.untrusted,
            "source_run": self.source_run,
            "created": self.created,
        }

    @classmethod
    def from_file(cls, path: Path) -> "Note":
        meta, body = _read_frontmatter(path)
        return cls(
            id=meta.get("id") or path.stem,
            kind=meta.get("kind", "lesson"),
            text=body,
            status=meta.get("status", DRAFT),
            untrusted=bool(meta.get("untrusted", False)),
            source_run=meta.get("source_run", ""),
            created=meta.get("created", _now()),
        )


class Brain:
    def __init__(self, home: Path):
        self.home = Path(home)

    # ------------------------------------------------------------------ setup

    def ensure(self) -> "Brain":
        for sub in ("skills", "lessons", "preferences", "runs"):
            (self.home / sub).mkdir(parents=True, exist_ok=True)
        gi = self.home / ".gitignore"
        if not gi.exists():
            gi.write_text("runs/\nconfig.yaml\n*.db\n")
        if shutil.which("git") and not (self.home / ".git").exists():
            self._git("init", "-q")
            self._git("config", "user.name", "ouro")
            self._git("config", "user.email", "ouro@localhost")
            self.commit("ouro: new brain")
        return self

    def _git(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run(["git", "-C", str(self.home), *args], capture_output=True, text=True)

    def commit(self, message: str) -> bool:
        """Commit every change to the brain. Returns False when there was nothing to commit."""
        if not (self.home / ".git").exists():
            return False
        self._git("add", "-A")
        return self._git("commit", "-q", "-m", message).returncode == 0

    # ------------------------------------------------------------------- undo

    def _undoable(self) -> tuple[str, str] | None:
        """The newest change that `undo` may reverse: (sha, subject), or None.

        Skips the brain's first commit, your own saved edits, undo commits themselves,
        and changes that were already undone."""
        log = self._git("log", "--format=%H%x1f%s%x1f%b%x1e")
        if log.returncode != 0:
            return None
        root = set(self._git("rev-list", "--max-parents=0", "HEAD").stdout.split())
        entries = [e.strip("\n").split("\x1f") for e in log.stdout.split("\x1e") if e.strip()]
        undone = {m.group(1) for _, subject, body in entries if subject.startswith(UNDO_PREFIX)
                  for m in [re.search(r"Reverts ([0-9a-f]{40})", body)] if m}
        for sha, subject, _ in entries:
            if sha in root or sha in undone or subject.startswith((UNDO_PREFIX, EDIT_PREFIX)):
                continue
            return sha, subject
        return None

    def undo(self) -> dict[str, Any]:
        """Reverse the newest change to the brain (a run, good, wrong, teach, approve, forget).

        Your own uncommitted edits are saved first and never undone. Calling it again goes
        one change further back. Returns {"ok", "undone", "files", "error"}."""
        if not (self.home / ".git").exists():
            return {"ok": False, "undone": "", "files": [], "error": "the brain has no history yet"}
        if self._git("status", "--porcelain").stdout.strip():
            self.commit(f"{EDIT_PREFIX} your changes")
        target = self._undoable()
        if target is None:
            return {"ok": False, "undone": "", "files": [], "error": "there is nothing to undo"}
        sha, subject = target
        files = [f for f in self._git("show", "--format=", "--name-only", sha).stdout.splitlines() if f]
        if self._git("revert", "--no-commit", sha).returncode != 0:
            self._git("revert", "--abort")
            self._git("reset", "-q", "--hard", "HEAD")
            return {"ok": False, "undone": subject, "files": files, "error": (
                f"'{subject}' touched files that changed again later, so it can't be undone on its own. "
                f"Undo the newer changes first, or use git in {self.home}.")}
        self._git("commit", "-q", "-m", f"{UNDO_PREFIX} {subject}", "-m", f"Reverts {sha}")
        return {"ok": True, "undone": subject, "files": files, "error": ""}

    # ----------------------------------------------------------------- skills

    def _skill_path(self, name: str) -> Path:
        return self.home / "skills" / name / "SKILL.md"

    def skills(self) -> list[Skill]:
        return sorted(
            (Skill.from_file(p) for p in (self.home / "skills").glob("*/SKILL.md")),
            key=lambda s: s.name,
        )

    def get_skill(self, name: str) -> Skill | None:
        path = self._skill_path(slugify(name))
        return Skill.from_file(path) if path.exists() else None

    def write_skill(self, skill: Skill) -> None:
        skill.updated = _now()
        _write_frontmatter(self._skill_path(skill.name), skill.meta(), skill.body)

    def save_skill(
        self,
        name: str,
        description: str,
        body: str,
        *,
        files: list[dict[str, str]] | None = None,
        status: str = DRAFT,
        untrusted: bool = False,
        source_run: str = "",
        scope: str = "global",
        learned_by: str = "",
    ) -> Skill:
        """Create a skill, or update it in place (keeping its counters) if the name exists."""
        name = slugify(name)
        old = self.get_skill(name)
        if old:
            skill = old
            skill.description, skill.body, skill.version = description, body, old.version + 1
            skill.source_run = source_run or old.source_run
            skill.learned_by = learned_by or old.learned_by
            # An update never silently promotes: the stronger of the two trust levels
            # wins only when the new evidence is itself trusted.
            if status == TRUSTED and not untrusted:
                skill.status, skill.untrusted = TRUSTED, False
            elif untrusted:
                skill.untrusted = True
        else:
            skill = Skill(name, description, body, status=status, untrusted=untrusted,
                          source_run=source_run, scope=scope, learned_by=learned_by)
        self.write_skill(skill)
        root = self._skill_path(name).parent.resolve()
        for f in files or []:
            target = (root / f["path"]).resolve()
            if root not in target.parents or target.name == "SKILL.md":
                continue  # a skill may only add files inside its own folder
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(f["content"], encoding="utf-8")
        return skill

    def record_use(self, name: str, success: bool | None) -> Skill | None:
        """Count a use of a skill. A success with real evidence promotes a draft to trusted."""
        skill = self.get_skill(name)
        if not skill:
            return None
        skill.uses += 1
        if success is True:
            skill.wins += 1
            if skill.status == DRAFT and not skill.untrusted:
                skill.status = TRUSTED
        elif success is False:
            skill.losses += 1
        self.write_skill(skill)
        return skill

    def skill_files(self, name: str) -> list[str]:
        root = self._skill_path(slugify(name)).parent
        return sorted(str(p.relative_to(root)) for p in root.rglob("*") if p.is_file() and p.name != "SKILL.md")

    # ------------------------------------------------------------------ notes

    def notes(self, kind: str | None = None) -> list[Note]:
        kinds = [kind] if kind else list(NOTE_KINDS)
        out: list[Note] = []
        for k in kinds:
            out += [Note.from_file(p) for p in sorted((self.home / f"{k}s").glob("*.md"))]
        return out

    def add_note(self, kind: str, text: str, *, status: str = DRAFT, untrusted: bool = False,
                 source_run: str = "") -> Note | None:
        """Save a lesson or preference. Returns None if the same text is already known."""
        if kind not in NOTE_KINDS:
            raise ValueError(f"kind must be one of {NOTE_KINDS}")
        text = " ".join(text.split())
        if not text:
            return None
        norm = text.lower().rstrip(".")
        if any(n.text.lower().rstrip(".") == norm for n in self.notes(kind)):
            return None
        base = f"{kind[0]}-{slugify(text, 40)}"
        note_id, i = base, 2
        while (self.home / f"{kind}s" / f"{note_id}.md").exists():
            note_id, i = f"{base}-{i}", i + 1
        note = Note(note_id, kind, text, status=status, untrusted=untrusted, source_run=source_run)
        _write_frontmatter(self.home / f"{kind}s" / f"{note_id}.md", note.meta(), note.text)
        return note

    def _note_path(self, note_id: str) -> Path | None:
        for k in NOTE_KINDS:
            p = self.home / f"{k}s" / f"{note_id}.md"
            if p.exists():
                return p
        return None

    # -------------------------------------------------------------- any item

    def set_trusted(self, item_id: str) -> bool:
        """Approve a skill or note: it becomes trusted and is no longer marked untrusted."""
        skill = self.get_skill(item_id)
        if skill and skill.name == item_id:
            skill.status, skill.untrusted = TRUSTED, False
            self.write_skill(skill)
            return True
        path = self._note_path(item_id)
        if path:
            note = Note.from_file(path)
            note.status, note.untrusted = TRUSTED, False
            _write_frontmatter(path, note.meta(), note.text)
            return True
        return False

    def forget(self, item_id: str) -> bool:
        skill_dir = self.home / "skills" / item_id
        if (skill_dir / "SKILL.md").exists():
            shutil.rmtree(skill_dir)
            return True
        path = self._note_path(item_id)
        if path:
            path.unlink()
            return True
        return False

    def items_from_run(self, run_id: str) -> list[str]:
        ids = [s.name for s in self.skills() if s.source_run == run_id]
        ids += [n.id for n in self.notes() if n.source_run == run_id]
        return ids

    # ------------------------------------------------------------------- runs

    def save_run(self, run: dict[str, Any]) -> Path:
        path = self.home / "runs" / f"{run['id']}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(run, indent=2, ensure_ascii=False), encoding="utf-8")
        return path

    def load_run(self, run_id: str | None = None) -> dict[str, Any] | None:
        """Load a run by id, or the latest run when run_id is None."""
        runs_dir = self.home / "runs"
        if run_id is None:
            files = sorted(runs_dir.glob("*.json"))
            if not files:
                return None
            path = files[-1]
        else:
            path = runs_dir / f"{run_id}.json"
            if not path.exists():
                return None
        return json.loads(path.read_text(encoding="utf-8"))
