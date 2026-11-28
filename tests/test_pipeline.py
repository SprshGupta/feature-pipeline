"""End-to-end smoke test: the whole DAG runs and produces the expected artifacts."""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _run(stage):
    return subprocess.run(
        [sys.executable, "-m", "fpipe.run", stage],
        cwd=ROOT, capture_output=True, text=True,
    )


def test_end_to_end_runs():
    r = _run("all")
    assert r.returncode == 0, r.stderr
    assert (ROOT / "data" / "feature_store.db").exists()
    assert (ROOT / "data" / "training_set.csv").exists()
    assert "[feature_store] customer_features_v1" in r.stdout
