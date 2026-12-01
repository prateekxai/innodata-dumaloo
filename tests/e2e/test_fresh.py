"""e2e smoke: `mdrs fresh --seed 4242 --model mock` builds, validates and evaluates one scene.

Runs the real CLI in a subprocess (a separate Playwright instance from the test session's)."""

import json
import subprocess
import sys

import pytest

pytestmark = pytest.mark.browser


def test_fresh_with_mock(tmp_path):
    out = tmp_path / "f"
    proc = subprocess.run(
        [sys.executable, "-m", "mdrs.cli", "fresh", "--seed", "4242", "--model", "mock", "--out", str(out)],
        capture_output=True, text=True, timeout=600,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    result = json.loads(proc.stdout)
    assert result["accepted"] == 10 and result["rejected"] == 0
    assert result["models"]["mock"]["scored"] == 10
    assert (out / "results" / "scores.jsonl").is_file()
