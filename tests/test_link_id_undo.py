# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Undo and Redo of a new link id carry `harness.implements` also when the sidecar changed in
another place since (audit verify-6.45, V645-R-03): the sidecar kept the new id after Undo, and
`blocks verify` gave `unknown-interface`. EXAMPLE data (the flatsat example)."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from hds import project_rename
from hds.block_tie import plan_link_id
from hds.meta import load_meta

ROOT = Path(__file__).resolve().parents[1]
FLATSAT = ROOT / "src" / "hds" / "examples" / "flatsat"


@pytest.fixture
def project(tmp_path: Path) -> Path:
    folder = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, folder)
    return folder


def _elsewhere(path: Path) -> None:
    """A change in another place of the sidecar (a kind renamed in Types, a save)."""
    text = path.read_text(encoding="utf-8")
    assert "kind: Flatsat" in text
    path.write_text(text.replace("kind: Flatsat", "kind: FLT") + "# saved since\n", "utf-8")


def test_undo_and_redo_of_a_link_id_after_another_change_of_the_sidecar(project: Path) -> None:
    w101 = project / "W101.meta.yaml"
    plan = plan_link_id(project, "IF-1", "IF-101")
    project_rename.apply(plan)
    assert load_meta(w101).harness.implements == ("IF-101", "IF-2")
    _elsewhere(w101)
    done, left = project_rename.undo(plan)
    assert (done, left) == ([w101], [])  # was: ([], [W101.meta.yaml]), the new id kept
    meta = load_meta(w101)
    assert meta.harness.implements == ("IF-1", "IF-2") and meta.harness.kind == "FLT"
    assert w101.read_text(encoding="utf-8").endswith("# saved since\n")  # the rest stays
    done, left = project_rename.redo(plan)
    assert (done, left) == ([w101], [])
    assert load_meta(w101).harness.implements == ("IF-101", "IF-2")


def test_a_list_changed_since_is_left_and_named(project: Path) -> None:
    w101 = project / "W101.meta.yaml"
    plan = plan_link_id(project, "IF-1", "IF-101")
    project_rename.apply(plan)
    text = w101.read_text(encoding="utf-8").replace("[IF-101, IF-2]", "[IF-101, IF-2, IF-3]")
    w101.write_text(text, encoding="utf-8")
    done, left = project_rename.undo(plan)
    assert (done, left) == ([], [w101])  # the person tied another link: left as it is
    assert w101.read_text(encoding="utf-8") == text
