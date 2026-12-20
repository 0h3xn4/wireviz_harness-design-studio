# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The pin table of a connector (`hds.gui.pin_table`), opened with "Pin table…" in the
Inspector: one row for each pin, the pin label (WireViz `pinlabels`) and the sidecar pin data of
a pinout. An edit of a cell is one undo step; a paste of a block from a spreadsheet is ONE undo
step, and a block that does not fit or a value that fails the sidecar check changes nothing.
EXAMPLE data only."""

from __future__ import annotations

import copy
from pathlib import Path

import pytest
import yaml
from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication, QKeySequence
from PySide6.QtWidgets import QApplication

from hds.gui import pin_table
from hds.gui import strings as S
from hds.gui.commands import DocStore, conn_id
from hds.gui.main_window import MainWindow
from hds.gui.pin_table import PinColumn, PinTableDialog, pin_table_columns
from hds.yaml_writer import HarnessDoc
from wireviz import wireviz

HEADERS = [
    "Pin",
    "Pin label",
    "Function",
    "Direction",
    "Level",
    "Role",
    "Description",
    "Shared",
    "Notes",
]
EMPTY = [""] * (len(HEADERS) - 2)


def _harness(doc: HarnessDoc) -> None:
    doc.add_connector("J1", "1-4", type="EXAMPLE plug")
    doc.add_connector("J2", "1-4")
    doc.set_signal("J1", "1", "PWR_EX")
    doc.add_wire(("J1", "1"), ("J2", "1"))


@pytest.fixture
def dialog(qtbot: object, store: DocStore) -> PinTableDialog:
    store.apply("set-up", _harness)
    store.undo_stack.clear()
    d = PinTableDialog(store, "J1")
    qtbot.addWidget(d)  # type: ignore[attr-defined]
    d.present()
    return d


def _set(d: PinTableDialog, row: int, column: int, text: str) -> bool:
    m = d.model
    return m.setData(m.index(row, column), text, Qt.ItemDataRole.EditRole)


def test_the_inspector_opens_the_pin_table(window: MainWindow) -> None:
    window.store.apply("set-up", _harness)
    window.store.select([conn_id("J1")])
    QApplication.processEvents()
    button = window.inspector.pin_button
    assert button is not None and button.text() == S.PIN_TABLE
    button.click()
    d = window.dialogs["pin_table"]
    assert isinstance(d, PinTableDialog) and d.isVisible() and d.cid == "J1"
    assert d.windowTitle() == S.PIN_TABLE_TITLE.format(cid="J1")
    assert d.model.headers == HEADERS
    assert d.model.rows[0] == ["1", "PWR_EX", *EMPTY]
    window.store.select([conn_id("J2")])
    QApplication.processEvents()
    assert window.inspector.pin_button is not None
    window.inspector.pin_button.click()
    assert window.dialogs["pin_table"].cid == "J2"  # type: ignore[attr-defined]
    window.store.select([])
    QApplication.processEvents()
    assert window.inspector.pin_button is None  # only for a connector


def test_a_cell_edit_is_one_undo_step(dialog: PinTableDialog, store: DocStore) -> None:
    assert _set(dialog, 1, 1, "SIG_EX")
    assert _set(dialog, 1, 3, "out")
    assert not _set(dialog, 1, 0, "9")  # the pin name is read only here
    assert store.undo_stack.count() == 2
    assert store.undo_stack.undoText() == S.UNDO_PIN_CELL.format(
        column="direction", cid="J1", pin="2"
    )
    assert store.doc.signals("J1")["2"] == "SIG_EX"
    assert store.doc.meta.pin("J1", "2").direction == "out"
    assert yaml.safe_load(store.doc.to_meta() or "{}")["pins"]["J1"]["2"] == {"direction": "out"}
    store.undo_stack.undo()
    assert dialog.model.rows[1] == ["2", "SIG_EX", *EMPTY]
    assert _set(dialog, 1, 1, "")  # an empty cell removes the value
    assert "2" not in store.doc.signals("J1")


def test_a_bad_value_is_refused(dialog: PinTableDialog, store: DocStore) -> None:
    assert not _set(dialog, 0, 3, "sideways")
    assert "J1:1, Direction" in dialog.outcome.text()
    assert store.undo_stack.count() == 0
    assert dialog.model.rows[0][3] == ""


def test_a_paste_is_one_undo_step(dialog: PinTableDialog, store: DocStore) -> None:
    dialog.table.setCurrentIndex(dialog.model.index(1, 1))
    text = "SIG_A\tEX function\tout\t3V3\nSIG_B\t\tin\t5V\tsignal\n"
    assert dialog.table.paste_text(text)
    assert store.undo_stack.count() == 1
    assert store.undo_stack.undoText() == S.UNDO_PIN_PASTE.format(n=9, cid="J1")
    assert dialog.model.rows[1:3] == [
        ["2", "SIG_A", "EX function", "out", "3V3", "", "", "", ""],
        ["3", "SIG_B", "", "in", "5V", "signal", "", "", ""],
    ]
    assert dialog.outcome.text() == S.PASTED_CELLS.format(n=9)
    store.undo_stack.undo()
    assert dialog.model.rows[1] == ["2", "", *EMPTY]
    store.undo_stack.redo()
    assert dialog.model.rows[2][5] == "signal"


def test_ctrl_v_pastes_the_clipboard(
    dialog: PinTableDialog, store: DocStore, qtbot: object
) -> None:
    QGuiApplication.clipboard().setText("in\nout\n")
    dialog.table.setFocus()
    dialog.table.setCurrentIndex(dialog.model.index(2, 3))
    qtbot.keySequence(dialog.table, QKeySequence.StandardKey.Paste)  # type: ignore[attr-defined]
    assert [r[3] for r in dialog.model.rows] == ["", "", "in", "out"]
    assert store.undo_stack.count() == 1


def test_a_paste_from_the_pin_column_goes_to_the_pins_it_names(
    dialog: PinTableDialog, store: DocStore
) -> None:
    """R104 TPL-05: the rows of a team's table come in its own order (an ICD order)."""
    assert dialog.paste_cells(0, 0, [["1", "A_EX"], ["2", "B_EX"]])
    assert store.doc.signals("J1") == {"1": "A_EX", "2": "B_EX"}
    assert dialog.paste_cells(0, 0, [["4", "D_EX"], ["2", "X_EX"]])
    assert store.doc.signals("J1") == {"1": "A_EX", "2": "X_EX", "4": "D_EX"}
    assert not dialog.paste_cells(0, 0, [["9", "X_EX"]])
    assert S.PASTE_NO_SUCH_PIN.format(row=1, pin="9", cid="J1") in dialog.outcome.text()
    assert not dialog.paste_cells(0, 0, [["3", "A"], ["3", "B"]])
    assert S.PASTE_PIN_TWICE.format(row=2, pin="3", first=1) in dialog.outcome.text()
    assert not dialog.paste_cells(0, 0, [["1"]])  # nothing to set
    assert store.undo_stack.count() == 2


@pytest.mark.parametrize(
    ("row", "column", "block", "message"),
    [
        (3, 1, [["A"], ["B"]], "room for 1 rows"),  # below the last pin
        (0, 4, [["5V", "signal", "EX", "true", "EX", "more"]], "room for 4 rows and 5 columns"),
        (-1, -1, [["A"]], S.PASTE_SELECT_CELL),
        (0, 1, [[""]], S.PASTE_NO_CELLS),
        (0, 1, [["A_EX", "f", "out"], ["B_EX", "f", "sideways"]], "J1:2, Direction"),
    ],
    ids=["rows", "columns", "no-cell", "empty", "bad-value"],
)
def test_a_paste_that_does_not_fit_or_fails_changes_nothing(
    dialog: PinTableDialog,
    store: DocStore,
    row: int,
    column: int,
    block: list[list[str]],
    message: str,
) -> None:
    before = (store.doc.to_yaml(), store.doc.to_meta())
    assert not dialog.paste_cells(row, column, block)
    assert message in dialog.outcome.text()
    assert dialog.outcome.text().startswith(S.NOT_CHANGED_NOTHING.format(error=""))
    assert (store.doc.to_yaml(), store.doc.to_meta()) == before
    assert store.undo_stack.count() == 0


def test_the_table_follows_the_document(dialog: PinTableDialog, store: DocStore) -> None:
    store.apply("pin", lambda d: d.add_pin("J1"))
    assert [r[0] for r in dialog.model.rows] == ["1", "2", "3", "4", "5"]
    store.apply("del", lambda d: d.remove_connector("J1"))
    assert dialog.model.rows == [] and not dialog.table.isEnabled()
    assert dialog.outcome.text() == S.PIN_TABLE_GONE.format(cid="J1")
    store.undo_stack.undo()
    assert len(dialog.model.rows) == 5 and dialog.table.isEnabled()


def test_one_function_gives_the_columns(
    dialog: PinTableDialog, store: DocStore, monkeypatch: pytest.MonkeyPatch, qtbot: object
) -> None:
    """A later column (such as a description) is one more entry of `pin_table_columns`."""
    extra = [*pin_table_columns(), PinColumn("contact_part", "Contact part")]
    monkeypatch.setattr(pin_table, "pin_table_columns", lambda: extra)
    d = PinTableDialog(store, "J1")
    qtbot.addWidget(d)  # type: ignore[attr-defined]
    assert d.model.headers == [*HEADERS, "Contact part"]
    assert d.paste_cells(0, 5, [["signal", "", "", "", "EX-CONTACT-01"]])
    assert store.doc.meta.pin("J1", "1").contact_part == "EX-CONTACT-01"


def test_the_saved_file_is_pure_wireviz(dialog: PinTableDialog, tmp_path: Path) -> None:
    assert dialog.paste_cells(0, 1, [["PWR_EX", "supply", "in"], ["RTN_EX", "return", "out"]])
    path = tmp_path / "pins.yml"
    dialog.store.save(path)
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert data["connectors"]["J1"]["pinlabels"] == ["PWR_EX", "RTN_EX", "", ""]
    assert set(data) == {"connectors", "cables", "connections"}
    harness = wireviz.parse(copy.deepcopy(data), return_types="harness")  # upstream, no hds
    assert harness.connectors["J1"].pinlabels[:2] == ["PWR_EX", "RTN_EX"]
    sidecar = yaml.safe_load((tmp_path / "pins.meta.yaml").read_text(encoding="utf-8"))
    assert sidecar["pins"]["J1"]["2"] == {"function": "return", "direction": "out"}


# ---- R104 TPL-05, TPL-13: a team's pin table pastes as it is -------------------------------------

TEAM_BLOCK = (
    "Pinout\tFunction\tDirection\tLevel\tDescription\n"
    "3\tEX_BUS\tI/O\t3V3\tEXAMPLE bus\n"
    "1\tEX_PWR\tPWR-IN\t28V\tEXAMPLE supply\n"
    "4\tEX_SPARE\t-\t\tEXAMPLE spare\n"
)


def test_a_team_block_with_headings_goes_into_its_columns_and_pins(
    dialog: PinTableDialog, store: DocStore
) -> None:
    """The headings put Function into Function (not into Pin label), the rows go to the pins
    they name (any order), and the direction words become direction, role and a kept note."""
    dialog.table.setCurrentIndex(dialog.model.index(2, 4))  # wherever the paste starts
    assert dialog.table.paste_text(TEAM_BLOCK)
    assert store.undo_stack.count() == 1
    p1, p3, p4 = (store.doc.meta.pin("J1", p) for p in ("1", "3", "4"))
    assert (p1.function, p1.direction, p1.role, p1.level) == ("EX_PWR", "in", "power", "28V")
    assert p1.notes == "direction word: PWR-IN"
    assert (p3.direction, p3.notes, p3.description) == (
        "bidir",
        "direction word: I/O",
        "EXAMPLE bus",
    )
    assert p4.direction is None and p4.notes is None and p4.function == "EX_SPARE"
    assert store.doc.signals("J1") == {"1": "PWR_EX"}  # the pin label is not touched
    text = dialog.outcome.text()
    assert "PWR-IN -> direction in, role power (1)" in text and "I/O -> direction bidir" in text


def test_an_unknown_heading_or_word_changes_nothing(
    dialog: PinTableDialog, store: DocStore
) -> None:
    assert not dialog.paste_cells(0, 0, [["Pinout", "Remarks"], ["1", "x"]])
    assert S.PASTE_UNKNOWN_HEADING.format(heading="Remarks") in dialog.outcome.text()
    assert not dialog.paste_cells(0, 0, [["Pinout", "Direction"], ["1", "UPWARD"]])
    assert "UPWARD is not a direction word" in dialog.outcome.text()
    assert store.undo_stack.count() == 0


def test_two_headings_for_one_column_name_the_column_title(
    dialog: PinTableDialog, store: DocStore
) -> None:
    """HF8-31: the refusal names the column as the table shows it, not its file key."""
    assert not dialog.paste_with_columns("Pin\tPin label\tPin label\n1\tA_EX\tB_EX\n")
    text = dialog.outcome.text()
    assert "Pin label" in text and "signal" not in text
    assert store.undo_stack.count() == 0


def test_tab_in_a_cell_editor_of_the_sheet_opens_the_next_cell_named(
    dialog: PinTableDialog, store: DocStore
) -> None:
    """HF8-32: the Pin table window is a sheet (Tab between cells, A11Y-01): Tab in a cell editor
    sets the value and opens the next cell, and that editor has the name of its cell."""
    from PySide6.QtTest import QTest

    table = dialog.table
    first = dialog.model.index(0, 1)
    table.setCurrentIndex(first)
    table.setFocus()
    QTest.keyClick(table, Qt.Key.Key_F2)
    editor = table.indexWidget(first)
    assert editor is not None and editor.accessibleName() == "Pin label of Pin 1"
    editor.setText("NEW_EX")  # type: ignore[attr-defined]
    QTest.keyClick(editor, Qt.Key.Key_Tab)
    QApplication.processEvents()
    assert dialog.model.text(0, 1) == "NEW_EX"
    after = table.indexWidget(dialog.model.index(0, 2))
    assert after is not None and after.accessibleName() == "Function of Pin 1"


def test_a_typed_direction_word_is_read_too(dialog: PinTableDialog, store: DocStore) -> None:
    assert _set(dialog, 1, 3, "PWR-RET")
    pin = store.doc.meta.pin("J1", "2")
    assert (pin.direction, pin.role, pin.notes) == (None, "return", "direction word: PWR-RET")
    assert _set(dialog, 1, 3, "out")  # a plain word takes the kept word away
    assert store.doc.meta.pin("J1", "2").notes is None


def test_paste_with_columns_picks_the_column_of_each_pasted_column(
    dialog: PinTableDialog, store: DocStore
) -> None:
    """Without headings the person picks the target of each column; the Pin column matches the
    rows by pin names."""
    text = "EX_TM\t4\tOUT\nEX_CMD\t2\tIN\n"
    assert not dialog.paste_with_columns(text)  # the window of the pick opens first
    pick = dialog.column_dialog
    assert pick is not None and pick.isVisible() and len(pick.choices) == 3
    for combo, key in zip(pick.choices, ("function", "pin", "direction"), strict=True):
        combo.setCurrentIndex(combo.findData(key))
    pick.accept()
    assert store.doc.meta.pin("J1", "4").function == "EX_TM"
    assert store.doc.meta.pin("J1", "2").direction == "in"
    assert store.undo_stack.count() == 1
    # a block with headings needs no pick
    assert dialog.paste_with_columns("Pinout\tLevel\n3\t5V\n")
    assert store.doc.meta.pin("J1", "3").level == "5V"


def test_the_window_reads_the_team_words_of_naming_json(window: MainWindow, tmp_path: Path) -> None:
    import json

    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "naming.json").write_text(
        json.dumps({"placeholder": False, "direction_words": {"STBY": {"direction": "in"}}}),
        encoding="utf-8",
    )
    doc = HarnessDoc()
    _harness(doc)
    doc.save(tmp_path / "EX.yml")
    window.open_file(tmp_path / "EX.yml")
    window.store.select([conn_id("J1")])
    QApplication.processEvents()
    panel = window.inspector.pin_panel
    assert panel is not None
    assert panel.paste_cells(0, 0, [["Pinout", "Direction"], ["2", "STBY"]])
    assert window.store.doc.meta.pin("J1", "2").direction == "in"
