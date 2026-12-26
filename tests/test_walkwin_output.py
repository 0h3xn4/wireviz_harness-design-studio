# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""WALKWIN-01 (R212, R-WALK-16): the command line ends with exit 0 when its output goes to a file
or a pipe whose encoding cannot hold a character of the text (a Windows console redirected to a
file uses code page 1252), and the frozen programs run in Python UTF-8 mode."""

from __future__ import annotations

import importlib.util
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT / "src" / "hds" / "examples" / "project"


def _freeze():  # tools/freeze.py
    spec = importlib.util.spec_from_file_location("freeze", ROOT / "tools" / "freeze.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _run_cp1252(*args: str, cwd: Path) -> subprocess.CompletedProcess[bytes]:
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("PYTHONUTF8")}
    env["PYTHONIOENCODING"] = "cp1252"  # as a redirected Windows console (wins over UTF-8 mode)
    return subprocess.run(
        [sys.executable, "-m", "hds.cli", *args], cwd=cwd, env=env, capture_output=True,
        timeout=120, check=False,
    )  # fmt: skip


def test_a_link_title_into_a_code_page_1252_pipe_ends_with_exit_0(tmp_path: Path) -> None:
    project = tmp_path / "project"
    shutil.copytree(PROJECT, project)
    done = _run_cp1252(
        "wires", "--project", ".", "--link", "IF-1", "--export", "p.ods", cwd=project
    )
    out = done.stdout.decode("cp1252")
    assert done.returncode == 0, done.stderr.decode("cp1252", "replace")
    assert (project / "p.ods").is_file()
    assert "wrote p.ods" in out
    # the character that the code page lacks is written as ?, the rest of the line stays
    assert "IF-1 (OBC ? Payload, RS422 data nominal), type data" in out


def test_the_error_stream_keeps_its_escape_for_a_character_the_page_lacks(tmp_path: Path) -> None:
    project = tmp_path / "project"
    shutil.copytree(PROJECT, project)
    done = _run_cp1252("wires", "--project", ".", "--link", "IF-1", cwd=project)
    assert done.returncode == 0
    assert "IF-1 (OBC \\u2194 Payload" in done.stderr.decode("cp1252")


def test_the_frozen_programs_run_in_utf8_mode(tmp_path: Path) -> None:
    fz = _freeze()
    option = "[('X utf8_mode=1', None, 'OPTION')]"
    windows = fz.spec_text(True, {fz.APP: tmp_path / "a.txt", fz.GUI: tmp_path / "g.txt"})
    cli, gui = windows.split("cli = EXE(", 1)[1].split("gui = EXE(", 1)
    assert option in cli and option in gui
    linux = fz.spec_text(False)
    assert linux.count(option) == 1 and "gui = EXE(" not in linux
