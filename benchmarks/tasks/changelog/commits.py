"""The commit history for each version, shared by _setup.py (via copy) and check.py."""

COMMITS = {
    "a": [
        "feat: add CSV export",
        "docs: explain the config file",
        "fix: handle empty input files",
        "chore: bump dependencies",
        "feat: dark mode for the viewer",
        "fix: crash when the folder name has spaces",
    ],
    "b": [
        "chore(ci): cache pip downloads",
        "feat(api): add pagination to /items",
        "fix(api): return 404 for unknown ids",
        "feat: command to reset the cache",
        "docs(readme): add install steps",
        "fix: timezone bug in daily report",
        "refactor: split the parser module",
        "feat(cli): --quiet flag",
    ],
}
