# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Highlight > Changed since… and Export picture with changes marked… on the System tab (roadmap
R73): a review board presents revision C of the block diagram and sees what was added or changed
since a Git revision, and what was removed. The example diagram is committed and tagged in a new
repository, then changed in the working tree. The devices are EXAMPLE data."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QFileDialog, QInputDialog

from hds.block_outputs import svg
from hds.blocks import FILE_NAME
from hds.gui import strings as S
from hds.gui.block_editor import BlockEditor
from hds.gui.block_highlight import CHANGED, Highlight
from hds.gui.main_window import MainWindow

ROOT = Path(__file__).resolve().parents[2]
PROJECT = ROOT / "tests" / "fixtures" / "project"

needs_git = pytest.mark.skipif(shutil.which("git") is None, reason="Git is not installed")
pytestmark = needs_git

PLAN = """\
format: 1
title: Changes test (EXAMPLE)
subsystems:
  Avionics: {}
  Power: {}
blocks:
  OBC: {type: flight, models: [FM, EM], subsystem: Avionics}
  PCDU: {type: flight, models: [FM, EM], subsystem: Power}
  STR: {type: flight, models: [FM], subsystem: Avionics}
  Payload: {type: flight, models: [FM]}
  EGSE: {type: egse}
interfaces:
- {id: IF-1, from: PCDU, to: OBC, name: 28 V power, type: power}
- {id: IF-2, from: OBC, to: Payload, name: RS422 data, type: data}
- {id: IF-3, from: OBC, to: STR, name: RS422 star tracker, type: data}
- {id: IF-4, from: EGSE, to: OBC, name: Test UART, type: data}
"""
EGSE_CAM = "  EGSE: {type: egse}\n  CAM: {type: flight, models: [FM]}\n"
# revision C: IF-2 renamed, IF-3 removed, Payload gets the EM, a new block CAM with a link
NOW = (
    PLAN.replace("name: RS422 data,", "name: RS422 data nominal,")
    .replace("- {id: IF-3, from: OBC, to: STR, name: RS422 star tracker, type: data}\n", "")
    .replace("Payload: {type: flight, models: [FM]}", "Payload: {type: flight, models: [FM, EM]}")
    .replace("  EGSE: {type: egse}\n", EGSE_CAM)
    + "- {id: IF-5, from: PCDU, to: CAM, name: 28 V power camera, type: power}\n"
)


def git(repo: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-c", "user.name=EXAMPLE", "-c", "user.email=example@example.invalid", *args],
        cwd=repo,
        check=True,
        capture_output=True,
    )


@pytest.fixture
def project(tmp_path: Path) -> Path:
    folder = tmp_path / "project"
    shutil.copytree(PROJECT, folder)
    (folder / FILE_NAME).write_text(PLAN, encoding="utf-8")
    git(folder, "init", "-q")
    git(folder, "add", ".")
    git(folder, "commit", "-q", "-m", "baseline")
    git(folder, "tag", "v1")
    (folder / FILE_NAME).write_text(NOW, encoding="utf-8")
    git(folder, "commit", "-q", "-a", "-m", "revision B")
    git(folder, "tag", "v2")
    return folder


def _editor(window: MainWindow, folder: Path) -> BlockEditor:
    assert window.open_project(folder)
    window.tabs.setCurrentWidget(window.system)
    editor = window.system.editor
    assert editor is not None
    return editor


def _faint(editor: BlockEditor) -> set[str]:
    canvas = editor.canvas
    return {k for k in canvas._items if canvas.is_faint(k)}


def _answer(monkeypatch: pytest.MonkeyPatch, text: str | None, seen: list | None = None) -> None:
    def fake(_parent, title, label, items, current=0, editable=True, *_a, **_k):
        if seen is not None:
            seen.append((title, label, list(items), current, editable))
        return (text or "", text is not None)

    monkeypatch.setattr(QInputDialog, "getItem", staticmethod(fake))


# ---- R-VIEW-10: what was added or changed stays, the rest is faint ------------------------------
def test_changed_since_keeps_the_added_and_changed_items(
    qapp: QApplication, project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    window = MainWindow()
    editor = _editor(window, project)
    seen: list = []
    _answer(monkeypatch, "v1", seen)
    editor.fill_highlight_menu()
    names = [a.objectName() for a in editor.highlight_menu.actions()]
    assert "block_action_highlight_changed" in names
    editor.actions_["highlight_changed"].trigger()
    # the tags are offered, the latest first; any revision can be typed
    title, label, items, current, editable = seen[0]
    assert title == S.BLK_HL_CHANGED_TITLE and label == S.BLK_HL_CHANGED_LABEL
    assert items == ["v2", "v1"] and current == 0 and editable
    assert editor.highlight == Highlight(CHANGED, rev="v1")
    editor.fill_highlight_menu()
    assert editor.actions_["highlight_changed"].isChecked()
    # IF-2 changed, IF-5 and CAM added, Payload changed; the ends of a changed link stay; STR
    # lost its link (IF-3, removed) but did not change itself
    assert _faint(editor) == {"interface:IF-1", "interface:IF-4", "block:EGSE", "block:STR"}
    assert not editor.canvas.is_faint("block:OBC")  # the end of IF-2, so that it reads
    assert not editor.canvas.is_faint("subsystem:Avionics")  # it holds OBC
    window.close()


# ---- VIS3-07: the canvas outlines the changed items, not the ends of changed links -------------
def _outlined(editor: BlockEditor) -> set[str]:
    """The keys of the items that the canvas draws a dashed outline round."""
    out = set()
    for key in editor.canvas._items:
        for item in editor.canvas.items_of(key):
            pen = getattr(item, "pen", None)
            if pen is not None and pen().style() == Qt.PenStyle.CustomDashLine:
                if not key.startswith("interface:"):
                    out.add(key)
    return out


def test_changed_since_outlines_only_the_changed_blocks(qapp: QApplication, project: Path) -> None:
    window = MainWindow()
    editor = _editor(window, project)
    assert _outlined(editor) == set()
    assert editor.highlight_changed("v1")
    # Payload changed and CAM was added; OBC and PCDU stay lit only as ends of changed links
    assert _outlined(editor) == {"block:Payload", "block:CAM"}
    assert not editor.canvas.is_faint("block:OBC")
    assert "2 blocks and 2 links outlined" in editor.counts.text()
    editor.set_highlight(None)
    assert _outlined(editor) == set()
    window.close()


# ---- R-VIEW-11: the state line counts and names what was removed --------------------------------
def test_the_state_line_names_what_was_removed(
    qapp: QApplication, project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    window = MainWindow()
    editor = _editor(window, project)
    assert editor.highlight_changed("v1")
    what = S.BLK_HL_CHANGED_SHORT.format(rev="v1")
    line = S.BLK_HL_STATE_CHANGED.format(what=what, blocks=2, bs="s", links=2, ls="s")
    line += S.BLK_HL_REMOVED.format(names="IF-3 (OBC - STR)")
    assert line in editor.counts.text()
    assert editor.last_message == line
    assert editor.highlight_button.isChecked() and "v1" in editor.highlight_button.toolTip()
    # nothing changed since v2: it says so, and every item is faint
    assert editor.highlight_changed("v2")
    unchanged = S.BLK_HL_STATE_UNCHANGED.format(what=S.BLK_HL_CHANGED_SHORT.format(rev="v2"))
    assert unchanged in editor.counts.text()
    window.close()


def test_many_removed_items_are_counted(qapp: QApplication, project: Path) -> None:
    (project / FILE_NAME).write_text(PLAN.split("interfaces:")[0], encoding="utf-8")
    window = MainWindow()
    editor = _editor(window, project)
    assert editor.highlight_changed("v1")
    what = S.BLK_HL_CHANGED_SHORT.format(rev="v1")
    names = "IF-1 (PCDU - OBC), IF-2 (OBC - Payload), IF-3 (OBC - STR)"
    line = S.BLK_HL_STATE_CHANGED.format(what=what, blocks=0, bs="s", links=0, ls="s")
    line += S.BLK_HL_REMOVED.format(names=names) + S.BLK_HL_REMOVED_MORE.format(n=1)
    assert line in editor.counts.text()
    window.close()


def test_a_revision_without_the_diagram_counts_every_item_as_added(
    qapp: QApplication, tmp_path: Path
) -> None:
    folder = tmp_path / "late"
    shutil.copytree(PROJECT, folder)
    (folder / FILE_NAME).unlink(missing_ok=True)
    git(folder, "init", "-q")
    git(folder, "add", ".")
    git(folder, "commit", "-q", "-m", "harnesses first")
    git(folder, "tag", "v0")
    (folder / FILE_NAME).write_text(PLAN, encoding="utf-8")
    window = MainWindow()
    editor = _editor(window, folder)
    assert editor.highlight_changed("v0")
    assert editor.last_message == S.BLK_HL_CHANGED_NO_FILE.format(rev="v0")
    assert _faint(editor) == set()
    window.close()


# ---- R-VIEW-12: without Git, or a wrong revision, it says why -----------------------------------
def test_without_git_or_with_a_wrong_revision_it_says_why(
    qapp: QApplication, project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    window = MainWindow()
    editor = _editor(window, project)
    editor.toggle_highlight_type("power")
    before = editor.highlight
    assert not editor.highlight_changed("no-such-tag")
    assert editor.highlight == before  # the highlight stays as it was
    assert editor.last_message.startswith(S.BLK_CHANGES_FAILED.format(rev="no-such-tag", error=""))
    _answer(monkeypatch, None)  # Cancel
    assert not editor.highlight_changed()
    assert editor.highlight == before
    monkeypatch.setattr("hds.gui.block_harness_commands.shutil.which", lambda _name: None)
    _answer(monkeypatch, "v1")
    assert not editor.highlight_changed()
    assert editor.last_message == S.BLK_NO_GIT
    assert editor.highlight == before
    window.close()


def test_a_folder_outside_git_says_so(qapp: QApplication, tmp_path: Path) -> None:
    folder = tmp_path / "loose"
    shutil.copytree(PROJECT, folder)
    (folder / FILE_NAME).write_text(PLAN, encoding="utf-8")
    window = MainWindow()
    editor = _editor(window, folder)
    assert not editor.highlight_changed("v1")
    assert editor.last_message.startswith(S.BLK_CHANGES_FAILED.format(rev="v1", error=""))
    assert editor.highlight is None
    window.close()


# ---- R-VIEW-13: a view only, and it follows edits -----------------------------------------------
def test_changed_since_is_a_view_that_follows_edits(
    qapp: QApplication, project: Path, tmp_path: Path
) -> None:
    window = MainWindow()
    editor = _editor(window, project)
    before = (project / FILE_NAME).read_bytes()
    plain = editor.export_picture(tmp_path / "plain.svg")
    assert editor.highlight_changed("v2")
    assert (project / FILE_NAME).read_bytes() == before
    out = editor.export_picture(tmp_path / "picture.svg")
    assert out is not None and plain is not None
    assert out.read_text(encoding="utf-8") == plain.read_text(encoding="utf-8")
    assert out.read_text(encoding="utf-8") == svg(editor.diagram, editor.status)
    # a link added now is a change since v2 at once (no Git call needed)
    new = editor.link("EGSE", "PCDU")
    assert new is not None
    assert not editor.canvas.is_faint(f"interface:{new}")
    assert not editor.canvas.is_faint("block:EGSE")
    assert editor.canvas.is_faint("interface:IF-1")
    window.close()


# ---- R-VIEW-15: Export picture with changes marked… --------------------------------------------
def test_export_with_changes_marked_uses_the_highlight_or_asks(
    qapp: QApplication, project: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    window = MainWindow()
    editor = _editor(window, project)
    assert "block_action_export_changes" in [
        a.objectName() for a in window.system.editor.actions_.values()
    ]
    # no highlight: it asks for the revision, then for the file (a PDF for the review board)
    seen: list = []
    _answer(monkeypatch, "v1", seen)
    starts: list[str] = []
    types: list[str] = []

    def save(_parent, _title, start, _filter, selected="", *_a, **_k):
        starts.append(start)
        types.append(selected)
        return str(tmp_path / "review.svg"), ""

    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(save))
    out = editor.export_changes_picture()
    assert out == tmp_path / "review.svg"
    assert seen[0][0] == S.BLK_EXPORT_CHANGES_REV_TITLE
    assert Path(starts[0]).name == "system.blocks.changes-since-v1.pdf"
    assert types == [S.BLK_EXPORT_PDF_A3]  # the type fits the proposed .pdf (VIS3-06)
    text = out.read_text(encoding="utf-8")
    assert "Outlined: added or changed since v1" in text and "removed: IF-3 (OBC - STR)" in text
    plain = editor.export_picture(tmp_path / "plain.svg")
    assert plain is not None and "Outlined" not in plain.read_text(encoding="utf-8")
    # with Changed since… on, its revision is used without a question
    assert editor.highlight_changed("v2")
    seen.clear()
    pdf = editor.export_changes_picture(path=tmp_path / "review.pdf")
    assert pdf is not None and pdf.read_bytes().startswith(b"%PDF")
    assert seen == []
    # a revision that cannot be read writes nothing
    assert editor.export_changes_picture("no-such-tag", tmp_path / "none.svg") is None
    assert not (tmp_path / "none.svg").exists()
    window.close()
