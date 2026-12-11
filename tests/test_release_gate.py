# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""AUD-42: the release workflow tags only a commit whose `ci` and `offline-audit` runs passed."""

from __future__ import annotations

import importlib
import json
import shutil
import subprocess
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "tools"
SHA = "a" * 40


def _gate() -> ModuleType:
    if str(TOOLS) not in sys.path:
        sys.path.insert(0, str(TOOLS))
    return importlib.import_module("release_gate")


def _run(name: str, status: str = "completed", conclusion: str | None = "success",
         **extra: Any) -> dict[str, Any]:  # fmt: skip
    run = {"name": name, "head_sha": SHA, "event": "push", "head_branch": "master",
           "status": status, "conclusion": conclusion, "run_number": 1, "run_attempt": 1,
           "html_url": f"https://example.invalid/{name}", "app": {"id": 15368}}  # fmt: skip
    run.update(extra)
    return run


def _verdict(*runs: dict[str, Any]) -> int:
    code, _lines = _gate().verdict({"workflow_runs": list(runs)}, SHA)
    return int(code)


def test_both_workflows_passed() -> None:
    assert _verdict(_run("ci"), _run("offline-audit")) == 0


@pytest.mark.parametrize("conclusion", ["failure", "cancelled", "timed_out", "action_required"])
def test_a_failed_or_cancelled_workflow_stops_the_release(conclusion: str) -> None:
    assert _verdict(_run("ci", conclusion=conclusion), _run("offline-audit")) == 1
    # a failure is final even while the other workflow still runs
    running = _run("offline-audit", status="in_progress", conclusion=None)
    assert _verdict(_run("ci", conclusion=conclusion), running) == 1


def test_a_running_or_missing_workflow_waits() -> None:
    assert _verdict(_run("ci", status="in_progress", conclusion=None), _run("offline-audit")) == 3
    assert _verdict(_run("ci")) == 3


def test_only_a_push_of_this_commit_to_master_counts() -> None:
    others = [
        _run("ci", head_sha="b" * 40),
        _run("ci", event="pull_request"),
        _run("ci", head_branch="feature"),
        _run("ci", app={"id": 1}),
    ]
    assert _verdict(*others, _run("offline-audit")) == 3


def test_the_newest_attempt_decides() -> None:
    old = _run("ci", conclusion="failure", run_attempt=1)
    rerun = _run("ci", conclusion="success", run_attempt=2)
    assert _verdict(old, rerun, _run("offline-audit")) == 0
    assert (
        _verdict(rerun, _run("ci", conclusion="failure", run_number=2), _run("offline-audit")) == 1
    )


def test_the_command_line(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    gate = _gate()
    answer = tmp_path / "runs.json"
    answer.write_text(json.dumps({"workflow_runs": [_run("ci")]}), encoding="utf-8")
    assert gate.main([str(answer), "--sha", SHA]) == 3
    assert gate.main([str(answer), "--sha", SHA, "--final"]) == 1
    assert "offline-audit: no run" in capsys.readouterr().out
    answer.write_text("{}", encoding="utf-8")
    assert gate.main([str(answer), "--sha", SHA]) == 1
    assert gate.main([str(tmp_path / "missing.json"), "--sha", SHA]) == 1


def test_the_tag_job_runs_the_gate_before_it_tags() -> None:
    data = yaml.safe_load((ROOT / ".github" / "workflows" / "release.yml").read_text("utf-8"))
    job = data["jobs"]["tag"]
    assert job["permissions"] == {"contents": "write", "actions": "read"}
    runs = [str(s.get("run", "")) for s in job["steps"]]
    gate = next(i for i, r in enumerate(runs) if "tools/release_gate.py" in r)
    tag = next(i for i, r in enumerate(runs) if "git push origin" in r)
    assert gate < tag
    assert "actions/runs?head_sha=" in runs[gate] and "--final" in runs[gate]
    assert job["timeout-minutes"] >= 80


@pytest.mark.skipif(sys.platform == "win32" or shutil.which("bash") is None, reason="needs bash")
def test_the_gate_step_waits_while_the_ci_runs(tmp_path: Path) -> None:
    """GitHub runs `shell: bash` as `bash -eo pipefail`: exit code 3 must not end the step."""
    data = yaml.safe_load((ROOT / ".github" / "workflows" / "release.yml").read_text("utf-8"))
    step = next(s for s in data["jobs"]["tag"]["steps"] if "release_gate.py" in s.get("run", ""))
    assert step["shell"] == "bash"
    count = tmp_path / "count"
    # Stubs: curl does nothing, sleep returns at once, the gate says "still runs" twice, then
    # "passed".
    stubs = f"""
curl() {{ :; }}
sleep() {{ :; }}
python3() {{
  n=$(( $(cat '{count}' 2>/dev/null || echo 0) + 1 )); echo "$n" > '{count}'
  [ "$n" -ge 3 ] && return 0 || return 3
}}
"""
    script = tmp_path / "step.sh"
    script.write_text(stubs + step["run"], encoding="utf-8")
    env = {"PATH": "/usr/bin:/bin", "GITHUB_API_URL": "x", "GITHUB_REPOSITORY": "x/y",
           "GITHUB_SHA": SHA, "RUNNER_TEMP": str(tmp_path), "TOKEN": "t"}  # fmt: skip
    done = subprocess.run(["bash", "--noprofile", "--norc", "-eo", "pipefail", str(script)],
                          env=env, capture_output=True, text=True, check=False)  # fmt: skip
    assert done.returncode == 0, done.stdout + done.stderr
    assert count.read_text().strip() == "3"
