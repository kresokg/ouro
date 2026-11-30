"""Checks the notes file. Run with cwd = the agent's folder and the version (a or b)."""

import re
import sys
from pathlib import Path

version = sys.argv[1]
src = Path(__file__).parent / version
page, out = {"a": ("page.html", "notes.md"), "b": ("article.html", "article-notes.md")}[version]
html = (src / page).read_text()
title = re.search(r"<title>(.*?)</title>", html, re.S).group(1).strip()
links = set(re.findall(r'href="([^"]+)"', html))

if not Path(out).exists():
    sys.exit(f"{out} is missing")
text = Path(out).read_text()
lines = [ln.rstrip() for ln in text.splitlines()]
first = next((ln for ln in lines if ln.strip()), "")
if first.strip() != f"# {title}":
    sys.exit(f"first line is {first!r}, expected '# {title}'")


def section(name: str) -> list[str]:
    try:
        start = next(i for i, ln in enumerate(lines) if ln.strip().lower() == f"## {name}".lower())
    except StopIteration:
        sys.exit(f"missing section '## {name}'")
    body = []
    for ln in lines[start + 1:]:
        if ln.startswith("#"):
            break
        body.append(ln)
    return body


bullets = [ln for ln in section("Key points") if re.match(r"\s*[-*] \S", ln)]
if not 3 <= len(bullets) <= 5:
    sys.exit(f"{len(bullets)} key points, expected 3 to 5")
found = set(re.findall(r"\]\((\S+?)\)", "\n".join(section("Links"))))
missing = {u.rstrip("/") for u in links} - {u.rstrip("/") for u in found}
if missing:
    sys.exit(f"links missing from '## Links': {sorted(missing)}")
print("ok")
