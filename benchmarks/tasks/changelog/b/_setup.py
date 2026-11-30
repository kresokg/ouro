"""Builds the git repo for this task, then is deleted before the agent starts."""

import subprocess
from pathlib import Path

COMMITS = ['chore(ci): cache pip downloads', 'feat(api): add pagination to /items', 'fix(api): return 404 for unknown ids', 'feat: command to reset the cache', 'docs(readme): add install steps', 'fix: timezone bug in daily report', 'refactor: split the parser module', 'feat(cli): --quiet flag']


def git(*args: str) -> None:
    subprocess.run(["git", "-c", "user.name=Dev", "-c", "user.email=dev@example.com", *args],
                   check=True, capture_output=True)


git("init", "-q")
for i, msg in enumerate(COMMITS):
    Path("app.txt").write_text(f"version {i}\n")
    git("add", "app.txt")
    git("commit", "-q", "-m", msg)
