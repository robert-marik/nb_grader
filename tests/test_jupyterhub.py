"""jupyterhub/check.py: errors go to stderr with exit 1 (shown to the student in JupyterLab)."""

import os
import subprocess
import sys
from pathlib import Path

CHECK = Path(__file__).resolve().parent.parent / "jupyterhub" / "check.py"


def run_check(stdin: bytes, tmp_path, **env) -> subprocess.CompletedProcess:
    clean = {k: v for k, v in os.environ.items() if k != "GEMINI_API_KEY"}
    return subprocess.run(
        [sys.executable, str(CHECK)], input=stdin, capture_output=True, env={**clean, "HOME": str(tmp_path), **env}
    )


def test_missing_key(tmp_path):
    r = run_check(b"{}", tmp_path)
    assert r.returncode == 1
    assert "Chybí API klíč" in r.stderr.decode()


def test_invalid_notebook(tmp_path):
    r = run_check(b"nic", tmp_path, GEMINI_API_KEY="x")
    assert r.returncode == 1
    assert "není platný Jupyter notebook" in r.stderr.decode()
