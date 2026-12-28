# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Accessibility audit 2 (roadmap R131, R-A11Y-30 to R-A11Y-41): what a screen reader gets over
the accessibility bus. The audit read the AT-SPI tree with Orca; these tests read the same texts
through `QAccessible` (the source of what Qt puts on the bus).

- A11Y2-01: a canvas describes only the selection while something is selected (the counts and
  keys were read again at each Tab step).
- A11Y2-02: a filled line edit is not described by its placeholder ("PCDU_J7, not given").
- A11Y2-03: a combo box without a label buddy has its name in front of its description (Linux);
  the From library label of Add connector names its box.
- A11Y2-04: the connection overview keeps its keys as its description (the walk is said once).
- A11Y2-05: Go to and Find command say how many rows match.
- A11Y2-06..09: wording (keyboard words, singular counts, metadata, About title).
- A11Y2-10: the page stacks of the work area have names (not "layered pane, layered pane").
- A11Y2-11: a far-end cell of the Pin matrix is read with its far connector.
- A11Y2-12: the Inspector's scroll area says what the fields are for.

Each test fails before the fix. All values are EXAMPLE data (a copy of the flatsat example)."""

from __future__ import annotations

import shutil
import sys
from pathlib import Path
from typing import Any

import pytest
from conftest import make_active  # the conftest of tests/gui (its folder is on sys.path)
from PySide6.QtCore import Qt
from PySide6.QtGui import QAccessible
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QLabel,
    QLineEdit,
    QStackedWidget,
    QWidget,
)

from hds.gui import a11y, command_search
from hds.gui import strings as S
from hds.gui.a11y import plural
from hds.gui.main_window import MainWindow

FLATSAT = Path(__file__).resolve().parents[2] / "src" / "hds" / "examples" / "flatsat"
LINUX = sys.platform.startswith("linux")


@pytest.fixture
def flatsat(tmp_path: Path) -> Path:
    root = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, root, ignore=shutil.ignore_patterns("inputs"))
    return root


def _described(widget: QWidget) -> str:
    """The description that Qt gives a screen reader for `widget`."""
    iface = QAccessible.queryAccessibleInterface(widget)
    assert iface is not None
    return iface.text(QAccessible.Text.Description)


# ---- A11Y2-02 (R-A11Y-32) -----------------------------------------------------------------------
def test_a_filled_line_edit_is_not_described_by_its_placeholder(qtbot: Any) -> None:
    host = QWidget()
    edit, tipped = QLineEdit(host), QLineEdit(host)
    edit.setAccessibleName("Name")
    edit.setPlaceholderText(S.NOT_GIVEN)
    tipped.setPlaceholderText(S.NOT_GIVEN)
    tipped.setToolTip("The part number of the BOM")
    qtbot.addWidget(host)
    host.show()  # the style polishes the fields
    QApplication.processEvents()
    assert _described(edit) == S.NOT_GIVEN  # empty: the placeholder is what it shows
    edit.setText("PCDU_J7")
    assert _described(edit) == "Name"  # its own name: a screen reader does not say it twice
    assert edit.placeholderText() == S.NOT_GIVEN  # the field itself is not changed
    edit.clear()
    assert _described(edit) == S.NOT_GIVEN
    tipped.setText("FS-DS09-M")  # a tooltip of its own stays the description
    assert _described(tipped) == "The part number of the BOM"
    edit.setAccessibleDescription("Own words")
    edit.setText("J1")
    assert _described(edit) == "Own words"


def test_the_filled_inspector_fields_are_not_read_as_not_given(
    window: MainWindow, flatsat: Path, qtbot: Any
) -> None:
    assert window.open_file(flatsat / "W201.yml")
    window.store.select(["conn:PCDU_J7"])
    QApplication.processEvents()
    name = window.inspector.findChild(QLineEdit, "inspector_id")
    assert name is not None and name.text() == "PCDU_J7"
    make_active(qtbot, window)
    name.setFocus()  # a screen reader reads the field when it gets the focus
    qtbot.waitUntil(name.hasFocus)
    assert S.NOT_GIVEN not in _described(name)
    filled = [
        e
        for e in window.inspector.findChildren(QLineEdit)
        if e.text() and e.placeholderText() == S.NOT_GIVEN and not e.toolTip()
    ]
    for edit in filled:
        edit.setFocus()
        qtbot.waitUntil(edit.hasFocus)
    assert len(filled) > 5
    assert all(e.accessibleDescription() == e.accessibleName() != "" for e in filled)


# ---- A11Y2-03 (R-A11Y-33) -----------------------------------------------------------------------
@pytest.mark.skipif(not LINUX, reason="Qt names a combo box by its label only on Linux")
def test_a_combo_box_without_a_label_has_its_name_in_its_description(
    window: MainWindow, flatsat: Path
) -> None:
    assert window.open_file(flatsat / "W201.yml")
    types = window.show_types()
    assert types is not None
    section = types.section  # type: ignore[attr-defined]
    assert _described(section).startswith(S.TYPES_SECTION)
    types.close()
    config = window.show_config()
    assert _described(config.profile).startswith(S.PROFILE + ". ")
    assert S.PROFILE_TIP in _described(config.profile)  # the tooltip is still read
    config.close()


def test_the_from_library_label_names_its_box(window: MainWindow, flatsat: Path) -> None:
    assert window.open_file(flatsat / "W201.yml")
    dialog = window.add_connector()
    assert dialog is not None
    labels = [label for label in dialog.findChildren(QLabel) if label.buddy() is dialog.source]
    assert [label.text() for label in labels] == [S.FROM_LIBRARY]
    assert isinstance(dialog.source, QComboBox)
    dialog.close()


def test_name_in_description_is_done_once() -> None:
    box = QComboBox()
    box.setAccessibleName("Paper")
    box.setToolTip("The paper of the PDF")
    a11y.name_in_description(box)
    a11y.name_in_description(box)
    assert box.accessibleDescription() == "Paper. The paper of the PDF"
    bare = QComboBox()
    bare.setAccessibleName("Section")
    a11y.name_in_description(bare)
    assert bare.accessibleDescription() == "Section"


# ---- A11Y2-05 (R-A11Y-35) -----------------------------------------------------------------------
def test_go_to_and_find_command_say_how_many_rows_match(
    window: MainWindow, flatsat: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    said: list[str] = []
    monkeypatch.setattr(command_search, "announce", lambda _w, text: said.append(text))
    monkeypatch.setattr(a11y, "announce", lambda _w, text: said.append(text))  # TypedCount
    assert window.open_project(flatsat)
    go_to = window.show_go_to()
    go_to.text.setText("OBC")
    go_to.count_said.flush()  # said once typing pauses (R-A11Y-96)
    n = go_to.results.topLevelItemCount()
    assert n and said[-1] == S.N_FOUND.format(n=go_to.search())
    go_to.close()
    finder = window.show_command_search()
    said.clear()
    finder.text.setText("zoom")
    finder.count_said.flush()
    assert said and said[-1].endswith(" found.")
    finder.text.setText("zzzz-no-such-command")
    assert finder.count_said.flush() == ""  # no count waits after "nothing found"
    assert finder.results.topLevelItemCount() == 0
    assert said[-1] != S.N_FOUND.format(n=0)  # nothing: the note says it, no "0 found."
    finder.close()


# ---- A11Y2-06 .. A11Y2-09 (R-A11Y-36 .. R-A11Y-39) ----------------------------------------------
def test_the_words_a_screen_reader_says() -> None:
    assert "click" not in S.OVERVIEW_SHOWN.split(":")[1].split("or")[0]
    assert S.OVERVIEW_SHOWN.startswith("Connection overview: Enter")
    assert plural(1, "splice") == "1 splice" and plural(2, "splice") == "2 splices"
    assert plural(0, "link") == "0 links"
    assert "none is filled in" not in S.METADATA_TIP
    assert S.ABOUT_TITLE == "About Harness Design Studio"


# ---- A11Y2-10 (R-A11Y-40) -----------------------------------------------------------------------
def _stack_names(window: MainWindow) -> dict[str, str]:
    """The name a screen reader gets for each page stack of the main window, by object name."""
    names = {}
    for stack in window.findChildren(QStackedWidget):
        iface = QAccessible.queryAccessibleInterface(stack)
        assert iface is not None
        names[stack.objectName() or repr(stack)] = iface.text(QAccessible.Text.Name)
    return names


def test_the_page_stacks_of_the_work_area_have_names(window: MainWindow, flatsat: Path) -> None:
    # empty start: the stack of the tab widget, of the Harness tab and of the System tab
    assert len(_stack_names(window)) == 3
    assert all(_stack_names(window).values()), _stack_names(window)
    tabs = window.tabs.findChild(QStackedWidget, "qt_tabwidget_stackedwidget")
    assert tabs is not None and tabs.accessibleName() == S.TAB_PAGES
    assert window.harness_page.accessibleName() == S.HARNESS_PAGE
    assert window.system.pages.accessibleName() == S.SYS_PAGES
    # a diagram open: the page stack of its Properties too, and the side panel that holds the
    # Properties or Propose harnesses… (HF10-13)
    assert window.open_project(flatsat)
    QApplication.processEvents()
    assert len(_stack_names(window)) == 5
    assert all(_stack_names(window).values()), _stack_names(window)


# ---- A11Y2-11 (R-A11Y-41) -----------------------------------------------------------------------
def test_a_far_end_cell_of_the_pin_matrix_names_its_connector(
    window: MainWindow, flatsat: Path
) -> None:
    assert window.open_file(flatsat / "W201.yml")
    tab = window.pin_matrix
    tab.refresh()
    model = tab.model
    role = Qt.ItemDataRole.AccessibleTextRole
    spoken: list[str] = []
    for r, row in enumerate(model.matrix.rows):
        for c in range(model.columnCount()):
            text = model.data(model.index(r, c), role)
            if text:
                spoken.append(text)
                assert row.kind == "pin" and c >= 7  # only the far-end cells of a pin row
    assert "PCDU_J7: pin 3" in spoken and "PCDU_J7: pin label RTN_SA" in spoken
    first = next(r for r, row in enumerate(model.matrix.rows) if row.kind == "pin")
    shown = model.data(model.index(first, 0), Qt.ItemDataRole.DisplayRole)
    assert shown and model.data(model.index(first, 0), role) is None  # its own text


# ---- A11Y2-12 (R-A11Y-42) -----------------------------------------------------------------------
def test_the_inspector_area_says_what_its_fields_are_for(window: MainWindow, flatsat: Path) -> None:
    assert window.open_file(flatsat / "W201.yml")
    window.store.select(["conn:PCDU_J7"])
    QApplication.processEvents()
    area = window.inspector.scroll_area
    assert "PCDU_J7" in area.accessibleDescription()
    assert "\u200b" not in area.accessibleDescription()  # not the line breaks of the title
