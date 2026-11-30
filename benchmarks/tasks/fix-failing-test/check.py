"""Checks that the tests pass and were not edited. Run with cwd = the agent's folder."""

import subprocess
import sys
from pathlib import Path

version = sys.argv[1]
src = Path(__file__).parent / version
for test in src.glob("test_*.py"):
    if Path(test.name).read_text() != test.read_text():
        sys.exit(f"{test.name} was changed; only the code may change")
r = subprocess.run([sys.executable, "-B", "-m", "unittest", "-q"], capture_output=True, text=True)
print(r.stdout + r.stderr)
sys.exit(r.returncode)
