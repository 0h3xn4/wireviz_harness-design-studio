# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""R161 check pass, batch G7: the small fixes of the command line and the files (CHK-A03, B03,
B07, B08, B11)."""

from __future__ import annotations

import os
import shutil
from pathlib import Path

import pytest
from test_plan_results import edit_test_sheet
from test_release_check import CLOSED

from hds.cli import main

EXAMPLE_CONFIG = (
    Path(__file__).resolve().parents[1] / "src" / "hds" / "examples" / "project" / "config"
)
needs_dot = pytest.mark.skipif(shutil.which("dot") is None, reason="Graphviz dot is missing")


def _run(capsys: pytest.CaptureFixture[str], *args: str) -> tuple[int, str, str]:
    code = main(list(args))
    got = capsys.readouterr()
    return code, got.out, got.err


# ---- CHK-A03: the kept plan is named, not counted as written ------------------------------------
@needs_dot
def test_export_project_names_the_kept_plan(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = tmp_path / "project"
    root.mkdir()
    (root / "W101.yml").write_text(CLOSED, encoding="utf-8")
    code, out, _ = _run(capsys, "export", "--project", str(root))
    assert code == 0 and "W101.yml: wrote 7 files" in out
    edit_test_sheet(root / "W101.ods", ["PASS", "PASS"])
    before = (root / "W101.ods").read_bytes()
    code, out, _ = _run(capsys, "export", "--project", str(root), "--labels")
    assert code == 0
    line = next(x for x in out.splitlines() if x.startswith("W101.yml:"))
    assert "wrote 7 files; plan kept as people filled it in (2 written test results)" in line
    assert (root / "W101.ods").read_bytes() == before


# ---- CHK-B03: a PATH folder that cannot be searched is passed over -----------------------------
def test_find_dot_passes_over_a_folder_it_may_not_search(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from hds import export

    good = tmp_path / "good"
    good.mkdir()
    dot = good / export._dot_name()
    dot.write_text("#!/bin/sh\n", encoding="utf-8")
    dot.chmod(0o755)
    closed = tmp_path / "closed"
    real = Path.is_file

    def is_file(self: Path) -> bool:
        if self.parent == closed:
            raise PermissionError(13, "Permission denied", str(self))
        return real(self)

    monkeypatch.setattr(Path, "is_file", is_file)
    assert export.find_dot(os.pathsep.join([str(closed), str(good)])) == dot


# ---- CHK-B07, CHK-B08: standard apply ---------------------------------------------------------
@pytest.fixture
def team(tmp_path: Path) -> Path:
    """A standard `Team` saved from the example config, whose library.json names `../library`
    (outside the config folder, as the flatsat has it)."""
    from hds import standards as st

    src = tmp_path / "src" / "config"
    shutil.copytree(EXAMPLE_CONFIG, src)
    (src.parent / "library").mkdir()
    (src / "library.json").write_text('{"folder": "../library"}\n', encoding="utf-8")
    std = tmp_path / "standards"
    st.apply(st.save_plan(src, std, "Team"))
    return std


def test_a_file_kept_on_the_first_apply_is_the_projects_own(team: Path, tmp_path: Path) -> None:
    from hds import standards as st

    new = tmp_path / "new" / "config"
    shutil.copytree(EXAMPLE_CONFIG, new)
    own = '{"placeholder": true}\n'
    (new / "emc.json").write_text(own, encoding="utf-8")
    first = st.apply_plan(team, "Team", new)
    assert "emc.json" in first.kept
    assert any(x.startswith("emc.json: kept (differs; ") for x in first.lines)
    st.apply(first)
    again = st.apply_plan(team, "Team", new)
    line = next(x for x in again.lines if x.startswith("emc.json"))
    assert line.startswith("emc.json: kept (differs (the project's own file); ")
    assert "changed in this project" not in "\n".join(again.lines)
    replaced = st.apply_plan(team, "Team", new, replace=True)
    line = next(x for x in replaced.lines if x.startswith("emc.json"))
    assert line.startswith("emc.json: replaced (differs (the project's own file); ")


def test_apply_names_a_library_outside_the_config_folder_that_is_not_there(
    team: Path, tmp_path: Path
) -> None:
    from hds import standards as st

    new = tmp_path / "new" / "config"
    plan = st.apply_plan(team, "Team", new)
    note = [x for x in plan.lines if x.startswith("Note: library.json")]
    assert len(note) == 1 and str(new / ".." / "library") in note[0]
    assert "no such folder" in note[0]
    (new.parent / "library").mkdir(parents=True)
    assert not [x for x in st.apply_plan(team, "Team", new).lines if x.startswith("Note:")]


# ---- CHK-B11: wires --import names the cable length that each wire takes ----------------------
TWO_WIRES = """\
connectors:
  J1: {pins: [1, 2]}
  J2: {pins: [1, 2]}
cables:
  C1: {wirecount: 2, length: 0.8, colors: [RD, BK]}
connections:
  - - J1: [1, 2]
    - C1: [1, 2]
    - J2: [1, 2]
"""


def test_wires_import_names_a_changed_cable_length(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    yml = tmp_path / "W1.yml"
    yml.write_text(TWO_WIRES, encoding="utf-8")
    csv = tmp_path / "w.csv"
    assert _run(capsys, "wires", str(yml), "--export", str(csv))[0] == 0
    text = csv.read_text(encoding="utf-8")
    assert text.count("0.8 m") == 2
    csv.write_text(text.replace("0.8 m", "900 mm"), encoding="utf-8")
    code, out, _ = _run(capsys, "wires", str(yml), "--import", str(csv))
    assert code == 0
    assert "0 wires added, 1 changed" in out
    assert "cable C1: length 0.8 m -> 0.9 m (all its wires)" in out
