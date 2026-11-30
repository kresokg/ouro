"""Checks CHANGELOG.md against the known history. Run with cwd = the agent's folder."""

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from commits import COMMITS  # noqa: E402

version = sys.argv[1]
want = {"feat": set(), "fix": set()}
for msg in COMMITS[version]:
    m = re.match(r"(\w+)(\([^)]*\))?: (.+)", msg)
    if m and m.group(1) in want:
        want[m.group(1)].add(m.group(3).strip())

if not Path("CHANGELOG.md").exists():
    sys.exit("CHANGELOG.md is missing")
lines = Path("CHANGELOG.md").read_text().splitlines()


def bullets(title: str) -> set[str]:
    try:
        start = next(i for i, ln in enumerate(lines) if ln.strip().lower() == f"## {title}".lower())
    except StopIteration:
        sys.exit(f"missing section '## {title}'")
    out = set()
    for ln in lines[start + 1:]:
        if ln.startswith("#"):
            break
        m = re.match(r"\s*[-*] (.+)", ln)
        if m:
            out.add(re.sub(r"\s*\(\w{7,40}\)$", "", m.group(1).strip().strip("`")))
    return out


for kind, title in (("feat", "Features"), ("fix", "Fixes")):
    got = bullets(title)
    if got != want[kind]:
        sys.exit(f"## {title}: got {sorted(got)}, expected {sorted(want[kind])}")
print("ok")
