# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The release gate: a release is made only from a commit whose CI ran and passed (AUD-42).

The tag job of .github/workflows/release.yml asks GitHub for the workflow runs of the commit that
it will tag (REST `actions/runs?head_sha=<sha>`, with curl in the workflow; this tool reads the
saved JSON answer and downloads nothing). Each required workflow (`ci`, which runs the tests, the
GUI tests on the real platforms, the timed test and the package builds with the pinned versions of
packaging/constraints.txt, and `offline-audit`) must have a run on a push to master for that commit
that completed with `success`. A workflow run fails when one of its jobs fails; a job that its
condition skips does not fail it.

Usage: python tools/release_gate.py RUNS.json [--sha SHA] [--require NAME ...]
Exit code: 0 every required workflow passed, 1 one failed or was cancelled, 3 one is still
queued or running or has no run yet (the workflow waits and asks again; at its time limit, or
with --final, a wait is a failure).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

REQUIRED = ("ci", "offline-audit")
GITHUB_ACTIONS = 15368  # the app id of GitHub Actions (CLAUDE.md, merge checks)
OK, FAILED, WAIT = 0, 1, 3


def _latest(runs: list[dict[str, Any]], name: str, sha: str) -> dict[str, Any] | None:
    """The newest run (highest run number, then attempt) of `name` on a push of `sha`."""
    mine = [
        r
        for r in runs
        if r.get("name") == name
        and r.get("head_sha") == sha
        and r.get("event") == "push"
        and r.get("head_branch") == "master"
        and (r.get("app") or {}).get("id", GITHUB_ACTIONS) == GITHUB_ACTIONS
    ]
    if not mine:
        return None
    return max(mine, key=lambda r: (int(r.get("run_number", 0)), int(r.get("run_attempt", 1))))


def verdict(
    data: dict[str, Any], sha: str, required: tuple[str, ...] = REQUIRED
) -> tuple[int, list[str]]:
    """(exit code, one line per required workflow) for the answer of `actions/runs`."""
    runs = data.get("workflow_runs")
    if not isinstance(runs, list):
        return FAILED, ["the answer holds no workflow_runs: cannot tell whether CI passed"]
    states, lines = [], []
    for name in required:
        run = _latest(runs, name, sha)
        if run is None:  # not started yet, or never: the workflow stops waiting at its limit
            states.append(WAIT)
            lines.append(f"{name}: no run on a push to master for {sha[:12]} yet")
            continue
        status, conclusion = run.get("status"), run.get("conclusion")
        where = run.get("html_url", "")
        if status != "completed":
            states.append(WAIT)
            lines.append(f"{name}: {status} ({where})")
        else:
            states.append(OK if conclusion == "success" else FAILED)
            lines.append(f"{name}: {conclusion} ({where})")
    # a failure is final even while another workflow still runs
    code = FAILED if FAILED in states else WAIT if WAIT in states else OK
    return code, lines


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Release only a commit whose CI passed")
    ap.add_argument("runs", type=Path, help="the JSON answer of actions/runs?head_sha=<sha>")
    ap.add_argument("--sha", required=True, help="the commit that the release tags")
    ap.add_argument("--require", nargs="+", default=list(REQUIRED), help="workflow names")
    ap.add_argument("--final", action="store_true", help="the last look: a wait is a failure")
    args = ap.parse_args(argv)
    try:
        data = json.loads(args.runs.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        print(f"release_gate: cannot read {args.runs}: {exc}", file=sys.stderr)
        return FAILED
    code, lines = verdict(data, args.sha, tuple(args.require))
    if args.final and code == WAIT:
        code = FAILED
    for line in lines:
        print(line)
    print({OK: "CI passed", FAILED: "CI did not pass: no release", WAIT: "CI still runs"}[code])
    return code


if __name__ == "__main__":
    sys.exit(main())
