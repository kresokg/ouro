"""The tools the agent can call. File tools are fenced to the working folder."""

from __future__ import annotations

import html
import os
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

import urllib.error
import urllib.request

MAX_OUTPUT = 20_000
_SECRET_ENV = re.compile(r"(KEY|TOKEN|SECRET|PASSWORD|PASSWD|CREDENTIAL|AUTH)", re.I)


class ToolError(Exception):
    """An error the model should see and can recover from."""


@dataclass
class Tool:
    name: str
    description: str
    input_schema: dict[str, Any]
    fn: Callable[[dict[str, Any]], str]

    def to_api(self) -> dict[str, Any]:
        return {"name": self.name, "description": self.description, "input_schema": self.input_schema}


def _schema(props: dict[str, Any], required: list[str]) -> dict[str, Any]:
    return {"type": "object", "properties": props, "required": required, "additionalProperties": False}


def _clip(text: str) -> str:
    if len(text) <= MAX_OUTPUT:
        return text
    return text[:MAX_OUTPUT] + f"\n... [cut: {len(text) - MAX_OUTPUT} more characters]"


class Workspace:
    """Resolves paths and refuses anything outside the working folder."""

    def __init__(self, root: Path):
        self.root = Path(root).resolve()

    def path(self, rel: str) -> Path:
        p = (self.root / rel).resolve()
        if p != self.root and self.root not in p.parents:
            raise ToolError(f"'{rel}' is outside the working folder {self.root}")
        return p


def _safe_env() -> dict[str, str]:
    """The shell gets the environment minus anything that looks like a credential."""
    return {k: v for k, v in os.environ.items() if not _SECRET_ENV.search(k)}


def _html_to_text(raw: str) -> str:
    raw = re.sub(r"(?is)<(script|style).*?</\1>", " ", raw)
    raw = re.sub(r"(?is)<a\s[^>]*href=[\"']([^\"']+)[\"'][^>]*>(.*?)</a>", r"\2 (\1)", raw)
    raw = re.sub(r"(?s)<[^>]+>", " ", raw)
    return re.sub(r"[ \t]+", " ", html.unescape(raw)).strip()


def build_tools(ws: Workspace, *, load_skill: Callable[[str], str], shell_timeout_s: int = 120) -> dict[str, Tool]:
    def read_file(a: dict[str, Any]) -> str:
        p = ws.path(a["path"])
        if not p.is_file():
            raise ToolError(f"no such file: {a['path']}")
        return _clip(p.read_text(encoding="utf-8", errors="replace"))

    def write_file(a: dict[str, Any]) -> str:
        p = ws.path(a["path"])
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(a["content"], encoding="utf-8")
        return f"wrote {len(a['content'])} characters to {a['path']}"

    def edit_file(a: dict[str, Any]) -> str:
        p = ws.path(a["path"])
        if not p.is_file():
            raise ToolError(f"no such file: {a['path']}")
        text = p.read_text(encoding="utf-8")
        n = text.count(a["old_text"])
        if n != 1:
            raise ToolError(f"old_text must appear exactly once, found {n} times")
        p.write_text(text.replace(a["old_text"], a["new_text"]), encoding="utf-8")
        return f"edited {a['path']}"

    def list_dir(a: dict[str, Any]) -> str:
        p = ws.path(a.get("path") or ".")
        if not p.is_dir():
            raise ToolError(f"not a folder: {a.get('path')}")
        entries = sorted(p.iterdir(), key=lambda e: (not e.is_dir(), e.name))
        lines = [f"{e.name}/" if e.is_dir() else f"{e.name}  ({e.stat().st_size} bytes)" for e in entries
                 if e.name not in {".git", "__pycache__"}]
        return "\n".join(lines) or "(empty)"

    def run_shell(a: dict[str, Any]) -> str:
        try:
            r = subprocess.run(a["command"], shell=True, cwd=ws.root, capture_output=True, text=True,
                               timeout=shell_timeout_s, env=_safe_env())
        except subprocess.TimeoutExpired:
            raise ToolError(f"command timed out after {shell_timeout_s}s")
        return _clip(f"exit code {r.returncode}\n--- stdout ---\n{r.stdout}\n--- stderr ---\n{r.stderr}")

    def fetch_url(a: dict[str, Any]) -> str:
        url = a["url"]
        if not url.startswith(("http://", "https://")):
            raise ToolError("only http and https URLs")
        req = urllib.request.Request(url, headers={"User-Agent": "ouro-agent"})
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                status, ctype = r.status, r.headers.get("content-type", "")
                text = r.read(2_000_000).decode("utf-8", errors="replace")
        except (urllib.error.URLError, TimeoutError) as e:
            raise ToolError(f"fetch failed: {e}")
        body = _html_to_text(text) if "html" in ctype else text
        return _clip(f"HTTP {status}\n{body}")

    tools = [
        Tool("read_file", "Read a text file in the working folder.",
             _schema({"path": {"type": "string"}}, ["path"]), read_file),
        Tool("write_file", "Create or overwrite a text file in the working folder.",
             _schema({"path": {"type": "string"}, "content": {"type": "string"}}, ["path", "content"]), write_file),
        Tool("edit_file", "Replace one exact occurrence of old_text with new_text in a file.",
             _schema({"path": {"type": "string"}, "old_text": {"type": "string"}, "new_text": {"type": "string"}},
                     ["path", "old_text", "new_text"]), edit_file),
        Tool("list_dir", "List a folder in the working folder (default: the working folder itself).",
             _schema({"path": {"type": "string"}}, []), list_dir),
        Tool("run_shell", "Run a shell command in the working folder and return its exit code and output.",
             _schema({"command": {"type": "string"}}, ["command"]), run_shell),
        Tool("fetch_url", "Fetch a web page or file over http(s) and return its text.",
             _schema({"url": {"type": "string"}}, ["url"]), fetch_url),
        Tool("load_skill", "Load the full instructions of one of your learned skills by name.",
             _schema({"name": {"type": "string"}}, ["name"]), lambda a: load_skill(a["name"])),
    ]
    return {t.name: t for t in tools}
