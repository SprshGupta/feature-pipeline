"""Determinism gate (plan.md §5): same input + same code => byte-identical features."""
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _hashes() -> str:
    r = subprocess.run(
        [sys.executable, "-m", "fpipe.run", "hash"],
        cwd=ROOT, capture_output=True, text=True,
    )
    assert r.returncode == 0, r.stderr
    m = re.search(r"DETERMINISM_HASHES=(.+)", r.stdout)
    assert m, f"no hash line in output:\n{r.stdout}"
    return m.group(1)


def test_two_runs_are_identical():
    assert _hashes() == _hashes()
