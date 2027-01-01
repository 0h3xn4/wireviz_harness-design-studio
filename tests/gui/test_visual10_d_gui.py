# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Visual audit 10, batch D (decision D2): one header for every window, with the long text
behind How this works (F1) (VIS10-04), one focus frame on a table instead of two (VIS10-06) and
About with the logo, the name and the version (VIS10-14). EXAMPLE data."""

from __future__ import annotations

import re
import shutil
from pathlib import Path

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QLabel, QWidget

from hds.gui import strings as S
from hds.gui.block_harness_commands import LinkHarnessDialog, ManyHarnessDialog
from hds.gui.dialogs import Dialog, NoteLabel
from hds.gui.main_window import MainWindow
from hds.gui.manual_window import ManualWindow, window_topic
from hds.gui.theme.qss import stylesheet
from hds.gui.window_header import AboutHeader, HeadText, WindowHeader

ROOT = Path(__file__).resolve().parents[2]
FLATSAT = ROOT / "src" / "hds" / "examples" / "flatsat"


@pytest.fixture
def flatsat(tmp_path: Path) -> Path:
    folder = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, folder)
    return folder


def _pump() -> None:
    for _ in range(5):
        QApplication.processEvents()


def _windows(window: MainWindow, flatsat: Path) -> dict[str, QWidget]:
    """The windows of VIS10-04 that open from a harness (and the Devices ones)."""
    assert window.open_file(flatsat / "W104.yml")
    _pump()
    devices = window.show_devices()
    out: dict[str, QWidget | None] = {
        "Change register": window.show_change_register(),
        "Types": window.show_types(),
        "Requirements": window.show_requirements(),
        "Team standards": window.show_standards(),
        "Parts of the project": window.show_project_parts(),
        "Config and parts": window.show_config(),
        "New harness": window.ask_new(),
        "Add solder joint": window.ask_solder_joint(),
        "Rename signal": window.show_rename_signal(),
        "Connect pins": window.connect_pins(),
        "Devices": devices,
        "New device": devices.new_device(),
    }
    _pump()
    for name, dialog in out.items():
        assert dialog is not None, name
    return {k: v for k, v in out.items() if v is not None}


def _header(dialog: QWidget) -> WindowHeader:
    header = dialog.findChild(WindowHeader)
    assert isinstance(header, WindowHeader), dialog.windowTitle()
    return header


# ---- VIS10-04 -----------------------------------------------------------------------------------
def test_each_window_starts_with_one_header_of_one_sentence(
    window: MainWindow, flatsat: Path
) -> None:
    for name, dialog in _windows(window, flatsat).items():
        header = _header(dialog)
        layout = dialog.layout()
        assert layout is not None and layout.itemAt(0).widget() is header, name
        line = header.line.text()
        # one sentence: NVDA reads the static text again on some Tab moves (A11YWIN-03)
        assert len(re.findall(r"[.!?](\s|$)", line)) <= 1, (name, line)
        assert len(line.split()) <= 25, (name, line)
        # the title is larger and bolder than the body (the window read as one block of text)
        body = dialog.font()
        assert header.title.font().pointSizeF() > body.pointSizeF(), name
        assert header.title.font().weight() > body.weight(), name
        assert header.line.property("muted") is True, name
        # the old paragraph is nowhere else in the window as a second intro
        long_notes = [
            n.text()
            for n in dialog.findChildren(NoteLabel)
            if n is not header.line and n.isVisible() and n.text() == line
        ]
        assert long_notes == [], name
        dialog.close()


def test_the_change_register_made_small_squeezes_no_line(window: MainWindow, flatsat: Path) -> None:
    """The smallest height counts the wrapped harness line as wrapped and the header as laid
    out: the table was squeezed below its three rows on Windows (gui windows-2022)."""
    assert window.open_file(flatsat / "W104.yml")
    _pump()
    dialog = window.show_change_register()
    assert dialog is not None
    _pump()
    dialog.resize(480, 1)  # as small as the window goes
    _pump()
    box = dialog.box
    shown = [box.itemAt(i) for i in range(box.count())]
    places = [item.geometry() for item in shown if item is not None and not item.isEmpty()]
    gaps = [b.top() - a.bottom() - 1 for a, b in zip(places, places[1:], strict=False)]
    assert min(gaps) >= box.spacing(), (gaps, dialog.size())
    assert dialog.table.height() >= dialog.table.minimumHeight()


def test_the_rest_of_the_old_intro_is_on_how_this_works(window: MainWindow, flatsat: Path) -> None:
    windows = _windows(window, flatsat)
    register = _header(windows["Change register"])
    assert register.help is not None
    assert register.help.text() == S.HEAD_HELP
    assert register.help.accessibleName() == S.HEAD_HELP  # the words it shows
    # seen on hover and heard on the button: nothing of the old paragraph is lost
    assert register.help.accessibleDescription() == S.CHG_MORE
    assert "a paste never removes one" in register.help.toolTip()
    assert "File &gt; Save" in register.help.toolTip()
    # the title names the harness
    assert register.title.text() == S.CHG_HEAD.format(name="W104")
    # a window whose intro was one sentence: the button says what it opens
    config = _header(windows["Config and parts"])
    assert config.help is not None
    assert config.help.accessibleDescription() == S.HEAD_HELP_TIP
    for dialog in windows.values():
        dialog.close()


def test_how_this_works_opens_the_part_of_the_manual_about_the_window(
    window: MainWindow, flatsat: Path
) -> None:
    windows = _windows(window, flatsat)
    for name in ("Change register", "Requirements", "Add solder joint"):
        dialog = windows[name]
        header = _header(dialog)
        assert header.help is not None
        header.help.click()
        _pump()
        manual = window.dialogs.get("help")
        assert isinstance(manual, ManualWindow), name
        assert manual.current == window_topic(dialog), name
    for dialog in windows.values():
        dialog.close()


def test_how_this_works_is_the_last_tab_stop_and_takes_no_first_focus(
    window: MainWindow, flatsat: Path
) -> None:
    for name, dialog in _windows(window, flatsat).items():
        header = _header(dialog)
        assert header.help is not None
        assert header.help.focusPolicy() != Qt.FocusPolicy.NoFocus, name  # F1 or Tab reach it
        dialog.activateWindow()
        _pump()
        assert QApplication.focusWidget() is not header.help, name
        stops = []
        step = dialog.nextInFocusChain()
        while step is not dialog:
            if dialog.isAncestorOf(step) and step.focusPolicy() != Qt.FocusPolicy.NoFocus:
                stops.append(step)
            step = step.nextInFocusChain()
        assert stops[-1] is header.help, (name, [type(s).__name__ for s in stops[-3:]])
        dialog.close()


def test_the_title_is_painted_and_not_a_second_window_title_for_a_screen_reader(
    window: MainWindow, flatsat: Path
) -> None:
    register = _windows(window, flatsat)["Change register"]
    header = _header(register)
    assert isinstance(header.title, HeadText)
    assert not isinstance(header.title, QLabel)  # no static text: the window has its title
    assert header.title.focusPolicy() == Qt.FocusPolicy.NoFocus
    register.close()


def test_the_title_follows_the_title_of_the_window(qtbot: object) -> None:
    dialog = Dialog("First")
    qtbot.addWidget(dialog)  # type: ignore[attr-defined]
    header = dialog.add_header("One sentence.")
    assert header.title.text() == "First"
    dialog.setWindowTitle("Second")
    assert header.title.text() == "Second"
    header.set_title("Own", follow=False)
    dialog.setWindowTitle("Third")
    assert header.title.text() == "Own"


def test_a_narrow_window_cuts_the_title_and_shows_it_whole_on_hover(qtbot: object) -> None:
    dialog = Dialog("A rather long title of a window that does not fit")
    qtbot.addWidget(dialog)  # type: ignore[attr-defined]
    header = dialog.add_header("One sentence.")
    dialog.show()
    header.title.resize(60, header.title.sizeHint().height())
    assert header.title.toolTip() == header.title.text()
    header.title.resize(2000, header.title.sizeHint().height())
    assert header.title.toolTip() == ""


def test_the_new_harness_windows_of_the_system_tab_have_the_header(qtbot: object) -> None:
    link = LinkHarnessDialog(["IF-1"], ["flight"], None, [])
    qtbot.addWidget(link)  # type: ignore[attr-defined]
    header = _header(link)
    assert header.line.text() == S.BLK_NEW_INTRO.format(ids="IF-1")
    assert header.help is not None and header.help.accessibleDescription() == S.BLK_NEW_MORE
    many = ManyHarnessDialog(Path("."), lambda _m: [], lambda _i, _m: "", ["flight"], None)
    qtbot.addWidget(many)  # type: ignore[attr-defined]
    header = _header(many)
    assert header.help is not None and header.help.accessibleDescription() == S.BLK_MANY_MORE


# ---- VIS10-06 -----------------------------------------------------------------------------------
def test_a_focused_table_has_a_thin_frame_and_its_cell_the_ring() -> None:
    sheet = stylesheet()
    views = re.search(r"QTableView, QTreeView, QListView, QListWidget \{[^}]*\}", sheet)
    assert views is not None and "border: 1px solid" in views.group(0)
    canvas = re.search(r"QGraphicsView \{[^}]*\}", sheet)
    assert canvas is not None and "border: 1px solid" in canvas.group(0)
    cell = re.search(r"QTableView::item:focus[^{]*\{[^}]*\}", sheet)
    assert cell is not None and "border: 2px solid" in cell.group(0)


# ---- VIS10-14 -----------------------------------------------------------------------------------
def test_about_has_the_logo_the_name_and_the_version_above_its_text(window: MainWindow) -> None:
    import hds
    import wireviz

    about = window.show_about()
    _pump()
    head = about.findChild(AboutHeader)
    assert isinstance(head, AboutHeader)
    layout = about.layout()
    assert layout is not None and layout.itemAt(0).widget() is head
    assert head.name.text() == S.APP_NAME
    assert hds.__version__ in head.line.text() and wireviz.__version__ in head.line.text()
    assert head.logo.width() == AboutHeader.LOGO
    # painted: the text field keeps all of it for the screen readers (A11Y4-09, W422-04)
    assert not head.findChildren(QLabel)
    assert about.text.hasFocus() or QApplication.focusWidget() in (None, about.text)
    assert about.text.toPlainText().startswith(f"Harness Design Studio {hds.__version__}")
    about.close()
