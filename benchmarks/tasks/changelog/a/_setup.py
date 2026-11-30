"""Builds the git repo for this task, then is deleted before the agent starts."""

import subprocess
from pathlib import Path

COMMITS = ['feat: add CSV export', 'docs: explain the config file', 'fix: handle empty input files', 'chore: bump dependencies', 'feat: dark mode for the viewer', 'fix: crash when the folder name has spaces']


def git(*args: str) -> None:
    subprocess.run(["git", "-c", "user.name=Dev", "-c", "user.email=dev@example.com", *args],
                   check=True, capture_output=True)


git("init", "-q")
for i, msg in enumerate(COMMITS):
    Path("app.txt").write_text(f"version {i}\n")
    git("add", "app.txt")
    git("commit", "-q", "-m", msg)
