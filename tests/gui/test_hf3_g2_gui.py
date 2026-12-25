# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Human factors audit 3, batch G2 (library drift and harness editing), in the Workbench:

- HF3-02: Update from library after an ICD change does not ask about the harness's own pin
  labels; Save selection under the connector's own entry records the new hash.
- HF3-03: a value typed in the Inspector without Enter is not lost at Close, window close or
  Open: the save question comes.
- HF3-10: Ungroup keeps the part data of each wire of a bundle.
- HF3-14: Cut, Paste and Add splice do nothing to the harness on the Pin matrix and Preview
  tabs; Cut names the wires that Paste does not bring back.
- HF3-15: Find says where the other place has matches when it finds nothing here.
- HF3-24: when both sides changed, the question says the list mixes them and can show the entry.
- HF3-25: Update from library updates every selected connector in one undo step.

The flatsat devices, harnesses and values are EXAMPLE data, not a real design."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLineEdit, QMessageBox

from hds.gui import strings as S
from hds.gui.commands import conn_id, wire_id
from hds.gui.library_window import KEEP, LibraryWindow
from hds.gui.main_window import MainWindow
from hds.library import entry_hash, load_library

FLATSAT = Path(__file__).resolve().parents[2] / "src" / "hds" / "examples" / "flatsat"


@pytest.fixture
def fs(tmp_path: Path) -> Path:
    folder = tmp_path / "fs"
    shutil.copytree(FLATSAT, folder)
    return folder


def _open(window: MainWindow, path: Path) -> None:
    window.open_file(path)
    window.activateWindow()
    window.tabs.setCurrentWidget(window.harness_page)
    QApplication.processEvents()


def _library(window: MainWindow) -> LibraryWindow:
    dialog = window.show_library()
    QApplication.processEvents()
    assert isinstance(dialog, LibraryWindow)
    assert dialog.library is not None
    return dialog


def _replace(path: Path, old: str, new: str) -> None:
    text = path.read_text(encoding="utf-8")
    assert old in text
    path.write_text(text.replace(old, new, 1), encoding="utf-8")


def _name_spare_pin(window: MainWindow) -> None:
    window.store.apply("name", lambda doc: doc.set_signal("OBC_J1", "2", "SPARE_2"))


def _icd_update(fs: Path) -> None:
    _replace(fs / "library" / "OBC.yml", "mpn: EX-DS09S-BS\n", "mpn: EX-DS09S-BS-V4\n")


# ---- HF3-02 ------------------------------------------------------------------------------------
def test_an_icd_update_does_not_ask_about_own_pin_labels(
    window: MainWindow, fs: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _open(window, fs / "W101.yml")
    _name_spare_pin(window)
    _icd_update(fs)
    dialog = _library(window)
    asked: list[str] = []
    monkeypatch.setattr(dialog, "confirm_update", lambda *a, **k: asked.append(a[0]) or KEEP)
    window.store.select([conn_id("OBC_J1")])
    taken = dialog.update_selection()
    assert asked == []
    assert taken and any("mpn" in t for t in taken)
    assert window.store.doc.connectors["OBC_J1"]["mpn"] == "EX-DS09S-BS-V4"
    assert window.store.doc.signals("OBC_J1")["2"] == "SPARE_2"


def test_save_selection_under_its_own_entry_records_the_hash(window: MainWindow, fs: Path) -> None:
    """The connector names the entry OBC_J1 (its fix is to go into the library): Save selection
    under that name writes the entry and records its hash, so library-drift has nothing left."""
    from dataclasses import replace

    lib = fs / "library"
    _open(window, fs / "W101.yml")

    def link(doc):  # type: ignore[no-untyped-def]
        doc.meta.connectors["OBC_J1"] = replace(doc.meta.connector("OBC_J1"), library="OBC_J1")
        doc.set_signal("OBC_J1", "1", "+28V_FIXED")

    window.store.apply("link", link)
    dialog = _library(window)
    window.store.select([conn_id("OBC_J1")])
    count = window.store.undo_stack.count()
    dialog.save_name.setText("OBC_J1")
    path = dialog.save_selection()
    assert path is not None and path.resolve() == (lib / "OBC_J1.yml").resolve()
    recorded = window.store.doc.meta.connector("OBC_J1").library_hash
    assert recorded == entry_hash(load_library(lib).find("OBC_J1"))
    assert window.store.undo_stack.count() == count + 1


# ---- HF3-03 ------------------------------------------------------------------------------------
def _type_in_inspector(window: MainWindow, text: str) -> QLineEdit:
    window.store.select([conn_id("OBC_J1")])
    QApplication.processEvents()
    editor = window.inspector.editors["id"]
    assert isinstance(editor, QLineEdit)
    editor.setFocus()
    QApplication.processEvents()
    editor.selectAll()
    QTest.keyClicks(editor, text)
    QApplication.processEvents()
    return editor


@pytest.mark.parametrize("how", ["close", "open", "window"])
def test_a_typed_value_brings_the_save_question(window: MainWindow, fs: Path, how: str) -> None:
    _open(window, fs / "W101.yml")
    _type_in_inspector(window, "OBC_PWR")
    asked: list[bool] = []

    def ask() -> str:
        asked.append(True)
        return "cancel"

    window.ask_unsaved = ask  # type: ignore[method-assign]
    if how == "close":
        assert not window.close_harness()
    elif how == "open":
        window.open_file(fs / "W102.yml")
    else:
        window.close()
        QApplication.processEvents()
    assert asked == [True]
    assert window.store.path == fs / "W101.yml"
    assert "OBC_PWR" in window.store.doc.connectors  # the typed value is in the document
    assert not window.store.is_saved
    assert "OBC_PWR" not in (fs / "W101.yml").read_text(encoding="utf-8")


# ---- HF3-10 ------------------------------------------------------------------------------------
def test_ungroup_keeps_the_part_of_each_wire(window: MainWindow, fs: Path) -> None:
    _open(window, fs / "W101.yml")
    window.store.select([wire_id("W1", 1), wire_id("W1", 2)])
    made = window.ungroup_cable()
    assert made is not None and len(made) == 2
    for cable, _ in made:
        attrs = window.store.doc.cables[cable]
        assert (attrs["pn"], attrs["mpn"], attrs["category"]) == (["FS-W22"], ["EX-W22"], "bundle")
    assert window.statusBar().currentMessage().startswith("Ungrouped W1")


# ---- HF3-14 ------------------------------------------------------------------------------------
@pytest.mark.parametrize("tab", ["pin_matrix", "preview"])
def test_cut_paste_and_splice_change_nothing_where_the_harness_is_not_shown(
    window: MainWindow, fs: Path, tab: str
) -> None:
    _open(window, fs / "W101.yml")
    window.store.select([conn_id("OBC_J1")])
    assert window.copy_selection() is not None
    window.tabs.setCurrentWidget(getattr(window, tab))
    QApplication.processEvents()
    before = (window.store.doc.to_yaml(), window.store.doc.to_meta())
    assert not window.cut()
    assert window.statusBar().currentMessage() == S.HARNESS_TABS_ONLY.format(what=S.CUT_WHAT)
    assert window.paste() is None
    assert window.add_splice() is None
    assert (window.store.doc.to_yaml(), window.store.doc.to_meta()) == before
    assert window.store.is_saved


def test_cut_names_the_wires_that_paste_does_not_bring_back(window: MainWindow, fs: Path) -> None:
    _open(window, fs / "W101.yml")
    window.store.select([conn_id("OBC_J1")])
    assert window.cut()
    message = window.statusBar().currentMessage()
    assert "2 wires to other connectors" in message
    assert "W1:1" in message and "W1:2" in message


# ---- HF3-15 ------------------------------------------------------------------------------------
def test_find_on_the_system_tab_names_the_matches_of_the_harness(
    window: MainWindow, fs: Path
) -> None:
    assert window.open_project(fs)
    _open(window, fs / "W101.yml")
    window.tabs.setCurrentWidget(window.system)
    QApplication.processEvents()
    dialog = window.show_find()
    dialog.text.setText("EX-DS09S")
    QApplication.processEvents()
    assert dialog.results.count() == 0
    n = len(window.store.doc.connectors) - 1  # OBC_J1 and TRX_J1 have this MPN
    assert dialog.note.text() == S.NOTHING_FOUND_HARNESS_HAS.format(n=n)


# ---- HF3-24 ------------------------------------------------------------------------------------
def test_both_sides_changed_says_the_list_mixes_them_and_shows_the_entry(
    window: MainWindow, fs: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A sidecar from before 6.38 (library_hash, no library_sections): the lines cannot tell
    their side, so the question says so and offers the entry to compare."""
    from dataclasses import replace

    _open(window, fs / "W101.yml")

    def old_sidecar(doc):  # type: ignore[no-untyped-def]
        doc.meta.connectors["OBC_J1"] = replace(doc.meta.connector("OBC_J1"), library_sections=())
        doc.set_signal("OBC_J1", "3", "RTN_FIXED")

    window.store.apply("fix", old_sidecar)
    _icd_update(fs)
    dialog = _library(window)
    seen: list[tuple[str, list[str]]] = []

    def shown(box: QMessageBox) -> int:
        seen.append((box.text(), [b.text() for b in box.buttons()]))
        show = next(b for b in box.buttons() if b.text() == S.UPDATE_SHOW_ENTRY)
        show.click()
        return 0

    monkeypatch.setattr(QMessageBox, "exec", shown)
    window.store.select([conn_id("OBC_J1")])
    count = window.store.undo_stack.count()
    assert dialog.update_selection() is None
    (text, buttons), = seen  # fmt: skip
    assert "The list mixes both changes" in text
    assert S.UPDATE_SHOW_ENTRY in buttons
    assert S.UPDATE_TAKE_CHANGES not in buttons  # no sections: nothing to take line by line
    assert window.store.undo_stack.count() == count
    current = dialog.entries.currentItem()
    assert current is not None and current.text(0) == "OBC:J1"
    assert "OBC:J1 is selected" in dialog.outcome.text()


# ---- HF3-25 ------------------------------------------------------------------------------------
def test_update_takes_every_selected_connector_in_one_step(
    window: MainWindow, fs: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _open(window, fs / "W101.yml")
    _replace(fs / "library" / "OBC.yml", "mpn: EX-DS09S-BS\n", "mpn: EX-DS09S-BS-V4\n")
    _replace(fs / "library" / "TRX.yml", "mpn: EX-DS09S-BS\n", "mpn: EX-DS09S-BS-V4\n")
    dialog = _library(window)
    window.store.select([conn_id("OBC_J1"), conn_id("TRX_J1")])
    count = window.store.undo_stack.count()
    taken = dialog.update_selection()
    assert taken is not None
    assert any(t.startswith("OBC_J1: mpn") for t in taken)
    assert any(t.startswith("TRX_J1: mpn") for t in taken)
    assert window.store.undo_stack.count() == count + 1
    doc = window.store.doc
    assert doc.connectors["OBC_J1"]["mpn"] == doc.connectors["TRX_J1"]["mpn"] == "EX-DS09S-BS-V4"
    assert dialog.outcome.text() == S.UPDATED_MANY.format(n=2, cids="OBC_J1, TRX_J1")


def test_several_edited_connectors_get_one_question(
    window: MainWindow, fs: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _open(window, fs / "W101.yml")

    def fix(doc):  # type: ignore[no-untyped-def]
        doc.set_signal("OBC_J1", "3", "RTN_A")
        doc.set_signal("TRX_J1", "3", "RTN_B")

    window.store.apply("fix", fix)
    dialog = _library(window)
    asks: list[list[tuple[str, str, str, list[str]]]] = []
    monkeypatch.setattr(dialog, "confirm_updates", lambda a, **k: asks.append(a) or KEEP)
    window.store.select([conn_id("OBC_J1"), conn_id("TRX_J1")])
    assert dialog.update_selection() is None
    assert [[a[0] for a in ask] for ask in asks] == [["OBC_J1", "TRX_J1"]]
    assert dialog.outcome.text() == S.UPDATES_KEPT.format(cids="OBC_J1, TRX_J1")
