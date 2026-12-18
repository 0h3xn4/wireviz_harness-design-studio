# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""HF5 batch J4: editing on the System tab.

- HF5-03: Paste after Cut brings the cut links back after another project was shown in
  between; a Paste in another project says that the links stay with their own project.
- HF5-08: Delete with the cursor in a field of the Properties deletes nothing.
- HF5-11: a link drawn after a Cut does not take the id of a cut link, nor an id that a
  harness names in `harness.implements`.
- HF5-22: a requirement ID that `config/requirements.csv` does not hold is named at once; the
  requirement fields offer the known IDs.
- HF5-23: a "Not changed: …" line does not stay under a later change that was made.
- HF5-13: the head of the System tab counts the findings of the harnesses too.

All values are EXAMPLE data (the flatsat example), not a real design."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from PySide6.QtGui import QGuiApplication

from hds import block_edit
from hds.blocks import FILE_NAME, load_blocks
from hds.example_copy import EXAMPLES
from hds.gui import strings as S
from hds.gui.block_editor import BlockEditor
from hds.gui.block_editor_base import harness_findings_text
from hds.gui.block_fields import ReqCompleter
from hds.gui.main_window import MainWindow


def _copy(tmp_path: Path, name: str) -> Path:
    root = tmp_path / name
    shutil.copytree(EXAMPLES / "flatsat", root)
    return root


@pytest.fixture
def flatsat(tmp_path: Path) -> Path:
    return _copy(tmp_path, "flatsat")


def _editor(window: MainWindow, folder: Path) -> BlockEditor:
    assert window.open_project(folder)
    editor = window.system.editor
    assert editor is not None
    editor.ask_delete_built = lambda *_a, **_k: True  # type: ignore[method-assign]
    return editor


def _cut_bob(editor: BlockEditor) -> None:
    editor.canvas.select(["block:BOB"])
    assert editor.cut() == 1
    assert editor.diagram.interface("IF-13") is None


# ---- HF5-03 ---------------------------------------------------------------------------------
def test_paste_after_cut_brings_the_links_back_after_another_project(
    window: MainWindow, tmp_path: Path
) -> None:
    one, two = _copy(tmp_path, "one"), _copy(tmp_path, "two")
    _cut_bob(_editor(window, one))
    _editor(window, two)
    _editor(window, one)
    editor = window.system.editor
    assert editor is not None
    assert editor.paste() == ["BOB"]
    for iid in ("IF-13", "IF-14"):
        assert editor.diagram.interface(iid) is not None, iid
    assert S.SYS_PASTE_SAME.format(ids="IF-13, IF-14") in editor.last_message
    saved = load_blocks(one / FILE_NAME)
    assert saved.interface("IF-13") is not None and saved.interface("IF-14") is not None


def test_another_project_says_where_the_cut_links_come_back(
    window: MainWindow, tmp_path: Path
) -> None:
    one, two = _copy(tmp_path, "one"), _copy(tmp_path, "two")
    _cut_bob(_editor(window, one))
    editor = _editor(window, two)
    pending = S.SYS_CUT_PENDING.format(
        n=2, s="s", what="BOB", ids="IF-13, IF-14", project=(one / FILE_NAME).parent
    )
    assert pending in window.statusBar().currentMessage()
    made = editor.paste()
    assert made and made != ["BOB"]  # BOB is in this copy: the paste is a copy
    waiting = S.SYS_CUT_WAITING.format(
        n=2, s="s", what="BOB", ids="IF-13, IF-14", project=(one / FILE_NAME).parent
    )
    assert waiting in editor.last_message
    assert S.SYS_PASTE_GONE.split("{")[0] not in editor.last_message


def test_the_same_project_opened_again_shows_no_note(window: MainWindow, flatsat: Path) -> None:
    _cut_bob(_editor(window, flatsat))
    _editor(window, flatsat)
    assert "come back only" not in window.statusBar().currentMessage()


# ---- HF5-08 ---------------------------------------------------------------------------------
def test_delete_in_a_properties_combo_deletes_nothing(window: MainWindow, flatsat: Path) -> None:
    editor = _editor(window, flatsat)
    window.activateWindow()
    editor.canvas.select(["block:OBC"])
    combo = editor.properties.block_type
    combo.setFocus()
    QGuiApplication.processEvents()
    assert window.focusWidget() is combo
    assert window.delete_selection() is False
    assert editor.diagram.block("OBC") is not None
    assert window.statusBar().currentMessage() == S.SYS_DELETE_IN_FIELD


def test_delete_on_the_canvas_still_deletes(window: MainWindow, flatsat: Path) -> None:
    editor = _editor(window, flatsat)
    window.activateWindow()
    name = editor.add_block("unit")
    assert name is not None
    editor.canvas.select([f"block:{name}"])
    editor.canvas.setFocus()
    QGuiApplication.processEvents()
    assert window.delete_selection() is True
    assert editor.diagram.block(name) is None


# ---- HF5-11 ---------------------------------------------------------------------------------
def test_free_link_id_skips_the_taken_ids(flatsat: Path) -> None:
    d = load_blocks(flatsat / FILE_NAME)
    assert block_edit.free_link_id(d) == d.next_interface_id() == "IF-17"
    assert block_edit.free_link_id(d, {"IF-20", "X-3"}) == "IF-21"
    out, iid = block_edit.add_link(d, "SCOE", "TRX", None, "data", {"IF-17"})
    assert iid == "IF-18" and out.interface("IF-18") is not None
    assert out.interface("IF-17") is None


def test_a_link_drawn_after_a_cut_does_not_take_the_cut_id(
    window: MainWindow, flatsat: Path
) -> None:
    editor = _editor(window, flatsat)
    editor.canvas.select(["block:JTAG-PROBE"])
    assert editor.cut() == 1
    assert editor.diagram.interface("IF-16") is None
    iid = editor.link("SCOE", "TRX")
    assert iid == "IF-17"
    assert editor.paste() == ["JTAG-PROBE"]
    back = editor.diagram.interface("IF-16")
    assert back is not None and back.from_block == "JTAG-PROBE"
    assert "new ID" not in editor.last_message


def test_a_new_link_does_not_take_an_id_that_a_harness_names(
    window: MainWindow, flatsat: Path
) -> None:
    meta = flatsat / "W101.meta.yaml"
    meta.write_text(
        meta.read_text(encoding="utf-8").replace(
            "implements: [IF-1, IF-2]", "implements: [IF-1, IF-2, IF-30]"
        ),
        encoding="utf-8",
    )
    editor = _editor(window, flatsat)
    assert editor.link("SCOE", "TRX") == "IF-31"


# ---- HF5-22 ---------------------------------------------------------------------------------
def test_an_unknown_requirement_id_is_named_at_once(window: MainWindow, flatsat: Path) -> None:
    editor = _editor(window, flatsat)
    editor.canvas.select(["interface:IF-3"])
    field = editor.properties.if_reqs
    field.setText("REQ-FS-010, REQ-FS-01")
    field.editingFinished.emit()
    assert editor.diagram.interface("IF-3").reqs == ("REQ-FS-010", "REQ-FS-01")  # type: ignore[union-attr]
    assert editor.last_message == S.BLK_REQS_UNKNOWN.format(ids="REQ-FS-01", verb="is", s="")


def test_a_known_requirement_id_says_nothing_more(window: MainWindow, flatsat: Path) -> None:
    editor = _editor(window, flatsat)
    editor.canvas.select(["interface:IF-3"])
    field = editor.properties.if_reqs
    field.setText("REQ-FS-001")
    field.editingFinished.emit()
    assert "requirements.csv" not in editor.last_message


def test_the_requirement_fields_offer_the_known_ids(window: MainWindow, flatsat: Path) -> None:
    editor = _editor(window, flatsat)
    for field in (editor.properties.if_reqs, editor.properties.block_reqs):
        completer = field.completer()
        assert isinstance(completer, ReqCompleter)
        completer.refresh()
        ids = completer.model().stringList()  # type: ignore[attr-defined]
        assert "REQ-FS-010" in ids
        field.setText("REQ-FS-010, REQ-FS-0")
        assert completer.splitPath(field.text()) == ["REQ-FS-0"]
        row = ids.index("REQ-FS-020")
        index = completer.model().index(row, 0)
        assert completer.pathFromIndex(index) == "REQ-FS-010, REQ-FS-020"


# ---- HF5-23 ---------------------------------------------------------------------------------
def test_a_refusal_does_not_stay_under_a_fold(window: MainWindow, flatsat: Path) -> None:
    editor = _editor(window, flatsat)
    assert not editor.rename("OBC", "PCDU")
    assert editor.last_message.startswith(S.BLK_REFUSED.split("{")[0])
    assert editor.fold(["Avionics"])
    assert editor.last_message == S.SYS_STEP_DONE.format(
        what=S.BLK_UNDO_FOLD.format(names="Avionics")
    )


def test_a_step_with_its_own_line_keeps_it(window: MainWindow, flatsat: Path) -> None:
    editor = _editor(window, flatsat)
    assert not editor.rename("OBC", "PCDU")
    iid = editor.link("SCOE", "TRX")
    assert editor.last_message == S.BLK_LINKED.format(id=iid, a="SCOE", b="TRX")


# ---- HF5-13 ---------------------------------------------------------------------------------
def test_the_head_counts_the_harness_findings(window: MainWindow, flatsat: Path) -> None:
    meta = flatsat / "W103.meta.yaml"
    text = meta.read_text(encoding="utf-8")
    meta.write_text(text.replace("mates_connector: J4", "mates_connector: J2", 1), encoding="utf-8")
    editor = _editor(window, flatsat)
    assert editor.verification is not None
    codes = [f.code for f in editor.verification.findings]
    assert "box-connector-shared" in codes
    head = editor.head_text()
    assert S.BLK_PROBLEMS_DIAGRAM.format(errors=0, warnings=0) in head
    assert harness_findings_text(editor.verification.findings) in head
    assert "harness warning" in head and "(Check)" in head


def test_a_clean_head_keeps_its_short_form(window: MainWindow, flatsat: Path) -> None:
    editor = _editor(window, flatsat)
    assert editor.verification is not None
    if not editor.verification.findings:
        assert "in the diagram" not in editor.head_text()
