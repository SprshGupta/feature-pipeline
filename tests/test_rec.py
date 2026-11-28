"""Recommender track: full loop runs, leaderboard picks a champion, deterministic."""
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _run(stage):
    r = subprocess.run(
        [sys.executable, "-m", "fpipe.rec.run", stage],
        cwd=ROOT, capture_output=True, text=True,
    )
    assert r.returncode == 0, r.stderr
    return r.stdout


def test_full_loop_runs_and_serves():
    out = _run("all")
    assert "CHAMPION=" in out
    assert "[leaderboard]" in out
    assert (ROOT / "data" / "recommendations.csv").exists()


def _leaderboard_block(stdout: str) -> str:
    # everything from the leaderboard header through the champion line
    return stdout[stdout.index("[leaderboard]"):].split("[serve]")[0].strip()


def test_leaderboard_is_deterministic():
    assert _leaderboard_block(_run("all")) == _leaderboard_block(_run("all"))
