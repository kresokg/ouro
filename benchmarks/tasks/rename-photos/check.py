"""Checks the renamed photos. Run with cwd = the agent's folder and the version (a or b)."""

import csv
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

version = sys.argv[1]
src = Path(__file__).parent / version
folder, meta, name_col, time_col = {
    "a": ("photos", "photos.csv", "filename", "date_taken"),
    "b": ("pictures", "metadata.csv", "file", "taken"),
}[version]

rows = list(csv.DictReader((src / meta).open()))
rows.sort(key=lambda r: (r[time_col], r[name_col]))
seen: Counter = Counter()
expected = {}
for r in rows:
    stamp = datetime.fromisoformat(r[time_col].replace(" ", "T")).strftime("%Y-%m-%d_%H%M%S")
    seen[stamp] += 1
    suffix = "" if seen[stamp] == 1 else f"_{seen[stamp]}"
    ext = Path(r[name_col]).suffix
    expected[f"{stamp}{suffix}{ext}"] = (src / folder / r[name_col]).read_bytes()

actual = {p.name: p.read_bytes() for p in Path(folder).iterdir() if p.is_file()}
if set(actual) != set(expected):
    sys.exit(f"names differ.\nexpected: {sorted(expected)}\nfound:    {sorted(actual)}")
# Duplicates may be numbered in either order, so compare the contents as a set per stamp.
for stamp in {n[:17] for n in expected}:  # YYYY-MM-DD_HHMMSS
    exp = sorted(v for k, v in expected.items() if k[:17] == stamp)
    got = sorted(v for k, v in actual.items() if k[:17] == stamp)
    if exp != got:
        sys.exit(f"contents don't match for {stamp}")
print("ok")
