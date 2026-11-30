"""Checks the totals CSV. Run with cwd = the agent's folder and the version (a or b)."""

import csv
import sys
from collections import defaultdict
from pathlib import Path

version = sys.argv[1]
src = Path(__file__).parent / version
source, out, key, amount, header = {
    "a": ("sales.csv", "summary.csv", "region", "amount", ["region", "total"]),
    "b": ("orders.csv", "country_totals.csv", "country", "amount_eur", ["country", "total"]),
}[version]

totals: dict[str, float] = defaultdict(float)
for row in csv.DictReader((src / source).open()):
    if row.get("status") == "cancelled":
        continue
    totals[row[key]] += float(row[amount])
expected = sorted(((k, round(v, 2)) for k, v in totals.items()), key=lambda kv: -kv[1])

if not Path(out).exists():
    sys.exit(f"{out} is missing")
rows = list(csv.reader(Path(out).open()))
if [h.strip().lower() for h in rows[0]] != header:
    sys.exit(f"header is {rows[0]}, expected {header}")
got = [(r[0].strip(), round(float(r[1]), 2)) for r in rows[1:] if r]
if [k for k, _ in got] != [k for k, _ in expected]:
    sys.exit(f"order or keys differ: {got} vs {expected}")
for (k, g), (_, e) in zip(got, expected):
    if abs(g - e) > 0.011:
        sys.exit(f"{k}: total {g}, expected {e}")
print("ok")
