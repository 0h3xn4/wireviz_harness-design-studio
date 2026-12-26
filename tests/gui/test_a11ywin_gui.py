# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Windows screen reader audit (roadmap R149, fixes R151, R-A11Y-70 to R-A11Y-74): what NVDA
hears. The audit listened with NVDA 2026.1 on Windows Server 2022 and 2025 runners. Qt 6.12
raises no UI Automation event for a changed accessible description (P-W1), so a text that only
changed the description was silent on Windows; announcements (UIA notifications) are heard.

- A11YWIN-01: a Tab step or a selection on the System tab and the Harness canvas is announced
  on Windows while the canvas has the focus.
- A11YWIN-02: an arrow on the pin face is announced on Windows.
- A11YWIN-03: a dialog intro, read again by NVDA on some Tab moves, keeps one short sentence; the
  rest is the help of the field it is about (tooltip and description).
- A11YWIN-04: the state of the Preview is announced on Windows, and the pane is a Tab stop while
  it shows a message instead of the picture.
- A11YWIN-05: on Windows only the Inspector's area is named "Inspector", not also the panel.

Linux stays as it was: Orca reads a changed description, an announcement too would be said
twice. The tests patch `sys.platform` of the module that asks (`a11y.sys`, `main_window.sys`).
Each test fails before the fix. All values are EXAMPLE data (a copy of the flatsat example)."""

from __future__ import annotations

import shutil
import types
from pathlib import Path
from typing import Any

import pytest
from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QAccessible, QFocusEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget
from shiboken6 import delete, isValid

from hds.gui import a11y, main_window
from hds.gui import strings as S
from hds.gui.a11y import say_description
from hds.gui.commands import DocStore
from hds.gui.config_dialog import ConfigDialog
from hds.gui.device_window import DeviceWindow
from hds.gui.edit_dialogs import ConnectPinsDialog
from hds.gui.export_dialog import ExportDialog
from hds.gui.library_window import LibraryWindow
from hds.gui.main_window import MainWindow
from hds.gui.project_export_dialog import ProjectExportDialog
from hds.gui.report_dialog import ProjectReportDialog

FLATSAT = Path(__file__).resolve().parents[2] / "src" / "hds" / "examples" / "flatsat"
SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="40" height="20">'
    '<rect width="40" height="20"/></svg>'
)


@pytest.fixture
def flatsat(tmp_path: Path) -> Path:
    root = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, root, ignore=shutil.ignore_patterns("inputs"))
    return root


def _on(monkeypatch: pytest.MonkeyPatch, platform: str, focused: QWidget | None) -> list[str]:
    """`a11y` runs as on `platform` with the focus in `focused` (None: anywhere); returns what it
    asks a screen reader to say. The focus is given by a patch: parallel test processes take the
    active window from one another, so a real focus is not reliable here. A `focused` that Qt
    deleted holds no focus (R-BLD-57): on Windows a late activation of the window can open the
    System tab again at the end of a test, and its new canvas asked about the deleted old one."""

    def has_focus_in(widget: QWidget) -> bool:
        if focused is None:
            return True
        return isValid(focused) and (widget is focused or widget.isAncestorOf(focused))

    monkeypatch.setattr(a11y, "sys", types.SimpleNamespace(platform=platform))
    monkeypatch.setattr(a11y, "has_focus_in", has_focus_in)
    said: list[str] = []
    monkeypatch.setattr(a11y, "announce", lambda _w, text: said.append(text))
    return said


# ---- the helper ---------------------------------------------------------------------------------
def test_a_new_description_is_announced_on_windows_only_with_the_focus(
    qtbot: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    widget = QWidget()
    qtbot.addWidget(widget)
    other = QWidget()
    said = _on(monkeypatch, "win32", widget)
    say_description(widget, "PCDU (1 of 5) (EXAMPLE)")
    assert widget.accessibleDescription() == "PCDU (1 of 5) (EXAMPLE)"
    assert said == ["PCDU (1 of 5) (EXAMPLE)"]
    say_description(widget, "PCDU (1 of 5) (EXAMPLE)")  # nothing new: nothing said
    assert said == ["PCDU (1 of 5) (EXAMPLE)"]
    said = _on(monkeypatch, "win32", other)  # the focus elsewhere
    say_description(widget, "OBC (2 of 5) (EXAMPLE)")
    assert said == []
    said = _on(monkeypatch, "linux", widget)  # Orca reads the description: said once
    say_description(widget, "TRX (3 of 5) (EXAMPLE)")
    assert said == [] and widget.accessibleDescription() == "TRX (3 of 5) (EXAMPLE)"


def test_a_deleted_focus_widget_holds_no_focus(qtbot: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """R-BLD-57: the patched focus of `_on` outlives its widget without an error."""
    widget, gone = QWidget(), QWidget()
    qtbot.addWidget(widget)
    _on(monkeypatch, "win32", gone)
    delete(gone)  # as Qt deletes the old canvas when the System tab opens the diagram again
    assert not a11y.has_focus_in(widget)
    said = _on(monkeypatch, "win32", widget)
    say_description(widget, "OBC (2 of 5) (EXAMPLE)")
    assert said == ["OBC (2 of 5) (EXAMPLE)"]


# ---- A11YWIN-01 (R-A11Y-70) ---------------------------------------------------------------------
def test_the_system_canvas_tab_walk_is_announced_on_windows(
    window: MainWindow, flatsat: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert window.open_project(flatsat)
    window.tabs.setCurrentWidget(window.system)
    QApplication.processEvents()
    editor = window.diagram_editor()
    assert editor is not None
    canvas = editor.canvas
    said = _on(monkeypatch, "win32", canvas)
    assert canvas.walk() is not None
    assert canvas.walk() is not None
    lines = [" ".join(s.split()) for s in said]
    assert len(lines) == 2 and "(1 of " in lines[0] and "(2 of " in lines[1], said
    assert said[-1] == canvas.accessibleDescription()


def test_the_harness_canvas_tab_walk_is_announced_on_windows(
    window: MainWindow, flatsat: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert window.open_file(flatsat / "W201.yml")
    QApplication.processEvents()
    canvas = window.canvas
    said = _on(monkeypatch, "win32", canvas)
    first = canvas.walk()
    assert first is not None
    assert said and first in said[-1] and "(1 of " in said[-1], said
    assert said[-1] == canvas.accessibleDescription()
    second = canvas.walk()
    assert second is not None and second in said[-1]


# ---- A11YWIN-02 (R-A11Y-71) ---------------------------------------------------------------------
def test_the_pin_face_arrows_are_announced_on_windows(
    window: MainWindow, flatsat: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert window.open_file(flatsat / "W201.yml")
    window.store.select(["conn:PCDU_J7"])
    QApplication.processEvents()
    panel = window.inspector.face_panel
    assert panel is not None
    picture = panel.picture
    order = picture.reading_order()
    assert len(order) > 1
    picture.set_current(order[0])
    said = _on(monkeypatch, "win32", picture)
    monkeypatch.setattr(picture, "hasFocus", lambda: True)  # the status bar stays hushed
    QTest.keyClick(picture, Qt.Key.Key_Right)
    assert picture.current == order[1]
    # the pin alone; the side and connector stay in the description (A11YWIN-10)
    assert said == [picture.status_text()]
    assert said[0].startswith("Pin ") and "(2 of " in said[0]
    assert picture.accessibleDescription() == f"{picture.description}. {said[0]}"


# ---- A11YWIN-03 (R-A11Y-72) ---------------------------------------------------------------------
INTROS = {
    "Connect pins": S.CONNECT_PINS_TEXT,
    "Connector library": S.LIBRARY_TEXT,
    "Devices": S.DEVICES_TEXT,
    "Export project": S.PEXP_TEXT,
    "Config and parts": S.CONFIG_TEXT,
    "Export": S.EXPORT_TEXT,
    "Project report": S.REPORT_TEXT,  # A11YWIN-08
}


@pytest.mark.parametrize("title", sorted(INTROS))
def test_a_dialog_intro_is_one_short_sentence(title: str) -> None:
    text = " ".join(INTROS[title].split())
    first = text.split(". ", 1)[0]
    assert len(first.split()) < 25, first
    assert first.rstrip(".") == text.rstrip("."), "the rest belongs to the fields"


def test_the_rest_of_each_intro_is_said_on_its_field(
    qtbot: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = DocStore()
    pins = ConnectPinsDialog(store)
    library = LibraryWindow(store)
    devices = DeviceWindow(store)
    pexp = ProjectExportDialog(store)
    config = ConfigDialog()
    export = ExportDialog(store)
    for dialog in (pins, library, devices, pexp, config, export):
        qtbot.addWidget(dialog)
    helps = [
        (pins.from_pins, S.PINS_COUNT_HELP),
        (pins.to_pins, S.PINS_COUNT_HELP),
        (pins.cable, S.CABLE_HELP),
        (pins.wires, S.WIRES_HELP),
        (library.entries, S.LIBRARY_ENTRIES_HELP),
        (devices.connectors, S.DEVICE_CONNECTORS_HELP),
        (pexp.folder.edit, S.PEXP_FOLDER_HELP),
        (pexp.table, S.PEXP_TABLE_HELP),
        (config.folder.edit, S.CONFIG_FOLDER_HELP),
        (export.folder.edit, S.EXPORT_FOLDER_HELP),
    ]
    for dialog in (pins, library, devices, pexp, config, export):
        dialog.show()
    QApplication.processEvents()
    pins.from_pins.setText("1-3")  # a filled field keeps its help (not its name: A11Y2-02)
    QApplication.processEvents()
    for widget, text in helps:
        assert widget.toolTip() == text  # seen on hover
        assert widget.accessibleDescription() == text  # heard once, on the field
    # nothing of the old intros is lost
    assert "harness.yml" in S.EXPORT_FOLDER_HELP and "saved first" in S.EXPORT_FOLDER_HELP
    assert "not checked" in S.CONFIG_FOLDER_HELP and "kinds/<KIND>" in S.CONFIG_FOLDER_HELP
    assert "excludes start unticked" in S.DEVICE_CONNECTORS_HELP
    assert "not current are ticked" in S.PEXP_TABLE_HELP
    for dialog in (pins, library, devices, pexp, config, export):
        dialog.close()


# ---- A11YWIN-04 (R-A11Y-73) ---------------------------------------------------------------------
def test_the_preview_state_is_announced_and_its_pane_takes_tab_on_windows(
    window: MainWindow, flatsat: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pane = window.preview
    assert pane.focusPolicy() == Qt.FocusPolicy.StrongFocus  # the message: UIA says focusable
    said = _on(monkeypatch, "win32", pane)
    pane._say("Graphviz is not installed, so there is no preview (EXAMPLE).")
    assert said == ["Graphviz is not installed, so there is no preview (EXAMPLE)."]
    pane._show(SVG, "", [])  # the picture: it is the Tab stop, not the pane
    assert pane.focusPolicy() == Qt.FocusPolicy.NoFocus
    assert pane.svg_widget.isVisibleTo(pane)
    pane._show("", "Drawing the diagram… (EXAMPLE)", [])
    assert pane.focusPolicy() == Qt.FocusPolicy.StrongFocus
    assert said[-1] == "Drawing the diagram… (EXAMPLE)"


# ---- A11YWIN-05 (R-A11Y-74) ---------------------------------------------------------------------
@pytest.mark.parametrize("platform", ["win32", "linux"])
def test_the_inspector_is_named_once_on_windows(
    platform: str, qtbot: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(main_window, "sys", types.SimpleNamespace(platform=platform))
    win = MainWindow()
    qtbot.addWidget(win)
    # Linux: the panel keeps its name, Orca says it once (HF7-25); Windows: the area alone
    panel = "" if platform == "win32" else S.INSPECTOR_NAME
    assert win.inspector.accessibleName() == panel
    assert win.inspector.scroll_area.accessibleName() == S.INSPECTOR_NAME
    win.close()


# ---- re-probe with NVDA: A11YWIN-07 to A11YWIN-10 (R-A11Y-80 to R-A11Y-83) ----------------------
def _face(window: MainWindow, flatsat: Path) -> Any:
    assert window.open_file(flatsat / "W201.yml")
    window.store.select(["conn:PCDU_J7"])
    QApplication.processEvents()
    panel = window.inspector.face_panel
    assert panel is not None
    return panel.picture


def test_the_pin_face_says_nothing_extra_when_the_focus_comes_in(
    window: MainWindow, flatsat: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    picture = _face(window, flatsat)
    picture.set_current(None)
    said = _on(monkeypatch, "win32", picture)
    monkeypatch.setattr(picture, "hasFocus", lambda: True)
    picture.focusInEvent(QFocusEvent(QEvent.Type.FocusIn, Qt.FocusReason.TabFocusReason))
    assert picture.current is not None  # the ring is on the first pin, in the description
    assert picture.status_text() in picture.accessibleDescription()
    assert said == []  # the focus event reads the description: not announced too (A11YWIN-07)
    QTest.keyClick(picture, Qt.Key.Key_Right)
    assert said == [picture.status_text()]


def test_the_preview_says_drawing_once_when_ctrl_5_brings_it(
    window: MainWindow, flatsat: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert window.open_file(flatsat / "W201.yml")
    pane = window.preview
    pane.last_svg = ""  # nothing drawn yet: the pane says it draws
    said = _on(monkeypatch, "win32", None)  # the focus anywhere: in the pane too
    monkeypatch.setattr(pane, "_start", lambda: None)  # no drawing in this test
    window.go_to_tab(pane)
    assert pane.accessibleDescription() == S.PREVIEW_DRAWING
    assert S.PREVIEW_DRAWING not in said  # the focus event reads it (A11YWIN-07)
    pane._say("Graphviz is not installed (EXAMPLE).")  # a later state is announced
    assert said[-1] == "Graphviz is not installed (EXAMPLE)."


def test_the_project_report_says_the_rest_on_its_field_and_button(qtbot: Any) -> None:
    dialog = ProjectReportDialog(DocStore())
    qtbot.addWidget(dialog)
    for widget, text in (
        (dialog.folder.edit, S.REPORT_FOLDER_HELP),
        (dialog.write_button, S.REPORT_WRITE_HELP),
    ):
        assert widget.toolTip() == text and widget.accessibleDescription() == text
    assert "requirement trace matrix" in S.REPORT_WRITE_HELP
    assert "changes no harness" in S.REPORT_TEXT


def _before(dialog: QWidget, widget: QWidget) -> Any:
    """The accessible sibling right before `widget` among the children of `dialog`."""
    root = QAccessible.queryAccessibleInterface(dialog)
    kids = [root.child(i) for i in range(root.childCount())]
    at = [i for i, kid in enumerate(kids) if kid.object() is widget]
    assert at and at[0] > 0
    return kids[at[0] - 1]


def test_config_lines_follow_a_box_so_nvda_leaves_them_out_of_the_dialog_text(
    qtbot: Any, tmp_path: Path
) -> None:
    dialog = ConfigDialog(tmp_path)
    qtbot.addWidget(dialog)
    dialog.show()
    QApplication.processEvents()
    # NVDA leaves out a text right after a grouping (a plain widget is a UIA Group)
    for line in (dialog.hint, dialog.library):
        before = _before(dialog, line)
        assert before.role() == QAccessible.Role.Client, before.text(QAccessible.Text.Name)
    assert dialog.hint.text()  # the hint of the first key
    assert dialog.value.accessibleDescription() == dialog.hint.text()  # said on Value
    assert dialog.value.toolTip() == dialog.hint.text()
    assert dialog.library.focusPolicy() == Qt.FocusPolicy.StrongFocus  # a Tab stop
    dialog.close()


def test_the_colour_note_of_a_pin_is_short_and_explained_once() -> None:
    assert S.FACE_TIP_CLASS.format(klass="power") == "Colour: power"
    assert "role class of its net" in S.FACE_VIEW_TIP  # A11YWIN-10
