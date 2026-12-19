# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""R116 housekeeping in the Workbench. The Export window offers the paper of the connection
overview PDF beside its tick (VIS4-07 had it on the command line only, `--paper`). HF6-17 rest:
a prefix typed in Types… and a replacement typed in Parts of the project are not dropped without
a word: closing asks Set / Discard / Cancel, and another change of the Types window keeps a typed
prefix. The focus frame of a table cell (A11Y-02) no longer cuts a name that just fits its
column ("Flight harness …" in Team standards). EXAMPLE data only."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

import pytest
from PySide6.QtWidgets import (
    QApplication,
    QStyle,
    QStyleOptionViewItem,
    QTableWidget,
    QTableWidgetItem,
)

from hds.drc.parts import import_parts
from hds.gui import export_dialog
from hds.gui import strings as S
from hds.gui.main_window import MainWindow
from hds.gui.pdf_option import OVERVIEW_PAPER_KEY, OverviewOption
from hds.gui.project_parts_dialog import ProjectPartsDialog
from hds.gui.recent import settings
from hds.gui.types_dialog import TypesDialog
from hds.vocabulary import load_types

FLATSAT = Path(__file__).resolve().parents[2] / "src" / "hds" / "examples" / "flatsat"


# ---- the paper of the overview PDF in the Export window ----------------------------------------
def test_the_overview_paper_is_a3_at_first_and_remembered(qtbot: Any) -> None:
    first = OverviewOption()
    qtbot.addWidget(first)
    assert not first.pdf and first.paper == "A3"
    assert first.tick.text() == S.EXPORT_OVERVIEW
    assert first.paper_box.accessibleName() == S.EXPORT_OVERVIEW_PAPER
    first.tick.setChecked(True)
    first.paper_box.setCurrentText("A1")
    assert settings().value(OVERVIEW_PAPER_KEY) == "A1"
    again = OverviewOption()
    qtbot.addWidget(again)
    assert again.paper == "A1"
    assert not again.pdf  # the tick is not remembered: an export writes what it wrote before


def test_the_export_window_passes_the_overview_paper(
    window: MainWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Fails before R116: the window had no paper for the overview, which was always A3."""
    folder = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, folder, ignore=shutil.ignore_patterns("inputs"))
    window.open_file(folder / "W201.yml")
    got: dict[str, object] = {}

    def fake(yml: Path, out: Path, **kwargs: object) -> export_dialog.ExportResult:
        got.update(kwargs)
        return export_dialog.ExportResult(out, yml.stem)

    monkeypatch.setattr(export_dialog, "export_harness", fake)
    monkeypatch.setattr(export_dialog.ExportDialog, "_open_errors", lambda self: 0)
    dialog = window.show_export()
    assert dialog.overview_tick is dialog.overview_option.tick
    dialog.folder.edit.setText(str(tmp_path / "out"))
    dialog.overview_tick.setChecked(True)
    dialog.overview_option.paper_box.setCurrentText("A2")
    dialog.pdf_option.paper_box.setCurrentText("A4")  # the PDF for print has its own paper
    dialog.export(wait=True)
    assert got["overview_pdf"] is True and got["overview_paper"] == "A2"
    assert got["paper"] == "A4"


# ---- HF6-17 rest: Types… ------------------------------------------------------------------------
@pytest.fixture
def types(qtbot: Any, tmp_path: Path) -> TypesDialog:
    cfg = tmp_path / "config"
    cfg.mkdir()
    dialog = TypesDialog(tmp_path, cfg)
    qtbot.addWidget(dialog)
    dialog.confirm = lambda lines: True  # type: ignore[method-assign]
    dialog.present()
    return dialog


def test_another_change_keeps_a_typed_prefix(types: TypesDialog) -> None:
    """Fails before: setting the splice prefix reloaded the window and put S back over a
    typed joint prefix (HF6-17)."""
    types.joint_prefix.setText("XJ")
    assert types.set_splice_prefix("SP")
    assert types.joint_prefix.text() == "XJ" and types.splice_prefix.text() == "SP"
    assert [e for e, _set in types.typed_prefixes()] == [types.joint_prefix]
    types.joint_prefix.setText("S")  # typed back to the file value: nothing typed
    assert types.typed_prefixes() == []


def test_closing_with_a_typed_prefix_asks(types: TypesDialog) -> None:
    """Fails before: Esc and Close dropped a typed prefix without a word (HF6-17)."""
    asked: list[str] = []
    types.ask_typed = lambda items: asked.append(items) or "cancel"  # type: ignore[method-assign]
    types.joint_prefix.setText("BJ")
    types.reject()  # Esc
    assert types.isVisible() and types.joint_prefix.text() == "BJ"
    assert not types.close()  # Close, the window's X
    assert len(asked) == 2 and S.TYPES_JOINT_PREFIX in asked[0] and "'BJ'" in asked[0]
    types.ask_typed = lambda items: "set"  # type: ignore[method-assign]
    assert types.close()
    assert load_types(types.config_dir).joint_prefix == "BJ"


def test_discard_drops_the_typed_prefix(types: TypesDialog) -> None:
    types.ask_typed = lambda items: "discard"  # type: ignore[method-assign]
    types.splice_prefix.setText("ZZ")
    assert types.close()
    assert types.splice_prefix.text() == "S" and not (types.config_dir / "types.json").exists()


def test_nothing_typed_closes_without_a_question(types: TypesDialog) -> None:
    def never(_items: str) -> str:
        raise AssertionError("asked with nothing typed")

    types.ask_typed = never  # type: ignore[method-assign]
    assert types.close()


# ---- HF6-17 rest: Parts of the project ----------------------------------------------------------
PARTS_CSV = (
    "Part,Category,Manufacturer,Part number,Description,Generic\n"
    "GEN-MD09-F,connector,,,Micro-D 9 socket generic (EXAMPLE),yes\n"
    "EX-MD09-F,connector,EXAMPLE Co,EX-MD9S-01,Micro-D 9 socket (EXAMPLE),no\n"
)
HARNESS = (
    "connectors:\n"
    "  J1:\n    type: Micro-D 9\n    pn: GEN-MD09-F\n    pins: [1, 2]\n"
    "  J2:\n    type: Micro-D 9\n    pn: GEN-MD09-F\n    pins: [1, 2]\n"
    "cables:\n  W1:\n    wirecount: 2\n    length: 1\n"
    "connections:\n  - - J1: [1, 2]\n    - W1: [1, 2]\n    - J2: [1, 2]\n"
)


@pytest.fixture
def parts(window: MainWindow, tmp_path: Path) -> ProjectPartsDialog:
    root = tmp_path / "proj"
    (root / "config").mkdir(parents=True)
    src = tmp_path / "parts.csv"
    src.write_text(PARTS_CSV, encoding="utf-8")
    assert import_parts(src, root / "config").ok
    (root / "A.yml").write_text(HARNESS, encoding="utf-8")
    window.open_file(root / "A.yml")
    window.actions_["project_parts"].trigger()
    QApplication.processEvents()
    dialog = window.dialogs["project_parts"]
    assert isinstance(dialog, ProjectPartsDialog)
    return dialog


def test_closing_parts_with_a_typed_replacement_asks(parts: ProjectPartsDialog) -> None:
    """Fails before: a typed actual part was dropped by Esc without a word (HF6-17)."""
    asked: list[tuple[str, str]] = []
    parts.ask_typed = lambda new, old: asked.append((new, old)) or "cancel"  # type: ignore[method-assign]
    parts.select_part("GEN-MD09-F")
    parts.new.setEditText("EX-MD09-F")
    parts.reject()
    assert parts.isVisible() and asked == [("EX-MD09-F", "GEN-MD09-F")]
    parts.ask = lambda text: True  # type: ignore[method-assign]  # the change list: yes
    parts.ask_typed = lambda new, old: "set"  # type: ignore[method-assign]
    assert parts.close()
    assert "pn: EX-MD09-F" in (parts.folder() / "A.yml").read_text(encoding="utf-8")


def test_replace_takes_what_was_typed_and_discard_drops_it(parts: ProjectPartsDialog) -> None:
    parts.select_part("GEN-MD09-F")
    parts.new.setEditText("EX-MD09-F")
    parts.ask = lambda text: False  # type: ignore[method-assign]  # No to the change list
    assert not parts.replace()
    assert not parts.typed  # seen: closing does not ask again
    parts.manufacturer.setText("Other Co (EXAMPLE)")
    assert parts.typed
    parts.ask_typed = lambda new, old: "discard"  # type: ignore[method-assign]
    assert parts.close()
    assert parts.new.currentText() == "" and parts.manufacturer.text() == ""


def test_closing_the_workbench_asks_about_typed_text(
    window: MainWindow, parts: ProjectPartsDialog
) -> None:
    parts.select_part("GEN-MD09-F")
    parts.new.setEditText("EX-MD09-F")
    parts.ask_typed = lambda new, old: "cancel"  # type: ignore[method-assign]
    assert not window.confirm_drafts()
    parts.ask_typed = lambda new, old: "discard"  # type: ignore[method-assign]
    assert window.confirm_drafts()


# ---- the focus frame of a table cell ------------------------------------------------------------
def _text_width(table: QTableWidget, row: int, focus: bool) -> int:
    """The width the style gives the text of the cell (row, 0), with or without the focus."""
    opt = QStyleOptionViewItem()
    index = table.model().index(row, 0)
    opt.rect = table.visualRect(index)
    opt.index = index
    opt.text = index.data()
    opt.features |= QStyleOptionViewItem.ViewItemFeature.HasDisplay
    if focus:
        opt.state |= QStyle.StateFlag.State_HasFocus
    return table.style().subElementRect(QStyle.SubElement.SE_ItemViewItemText, opt, table).width()


def test_the_focus_frame_of_a_cell_does_not_cut_its_text(qtbot: Any) -> None:
    """Fails before: the 2 px focus frame of a cell came on top of a column sized to its text,
    so the focused name lost 4 px and was cut ("Flight harness …", Team standards window)."""
    table = QTableWidget(2, 2)
    qtbot.addWidget(table)
    for row, text in enumerate(["Flight harness", "EGSE harness (EXAMPLE)"]):
        table.setItem(row, 0, QTableWidgetItem(text))
        table.setItem(row, 1, QTableWidgetItem("x"))
    table.resizeColumnsToContents()
    table.show()
    table.setFocus()
    table.setCurrentCell(0, 0)
    QApplication.processEvents()
    for row in (0, 1):
        assert _text_width(table, row, True) == _text_width(table, row, False)
    need = table.fontMetrics().horizontalAdvance("Flight harness")
    assert _text_width(table, 0, True) >= need
