# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Visual audit 3, batch X5: the setup lines of the start card on a laptop window (VIS3-02), a
long folder name (VIS3-14) and even lines (VIS3-15); the clear button of the search fields
(VIS3-11); Go to with long names (VIS3-12) and with no project (VIS3-13)."""

from __future__ import annotations

import shutil
from pathlib import Path

from PySide6.QtWidgets import QApplication, QToolButton

from hds.gui import strings as S
from hds.gui.main_window import MainWindow
from hds.gui.recent import RecentFiles

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


def _bench(folder: Path, name: str = "bench") -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    shutil.copy(FIXTURES / "bench.yml", folder / f"{name}.yml")
    shutil.copy(FIXTURES / "bench.meta.yaml", folder / f"{name}.meta.yaml")
    return folder / f"{name}.yml"


def _window(qtbot: object, width: int = 1440, height: int = 900) -> MainWindow:
    win = MainWindow()
    qtbot.addWidget(win)  # type: ignore[attr-defined]
    win.resize(width, height)
    win.show()
    QApplication.processEvents()
    return win


def _bottom(card: object, w: object) -> int:
    return w.mapTo(card, w.rect().bottomLeft()).y()  # type: ignore[attr-defined]


def _top(card: object, w: object) -> int:
    return w.mapTo(card, w.rect().topLeft()).y()  # type: ignore[attr-defined]


def test_a_laptop_window_shows_what_a_folder_lacks(tmp_path: Path, qtbot: object) -> None:
    """VIS3-02: five recent files and a folder without a config folder on a maximised laptop
    window (about 700 px): the lines show, the recent list gets shorter, nothing overlaps."""
    recent = RecentFiles()
    for i in range(5):
        recent.add(_bench(tmp_path / f"p{i}", f"h{i}"))
    win = _window(qtbot, 1280, 700)
    card = win.start_card
    assert card.height() < 640  # the room the card had in the audit
    assert card.setup_box.isVisibleTo(card)
    assert "config" in {
        k
        for k, (_s, label, _b) in card.setup_rows.items()
        if label.parentWidget().isVisibleTo(card)  # type: ignore[union-attr]
    }
    lst = card.recent_list
    assert lst.height() >= lst.minimumHeight()
    assert _bottom(card, lst) <= _top(card, card.setup_box)
    assert _bottom(card, card.setup_box) <= _top(card, card.new_button)
    assert _bottom(card, card.new_button) <= card.height()


def test_a_long_folder_name_is_shortened_and_keeps_its_colon(tmp_path: Path, qtbot: object) -> None:
    """VIS3-14: "In the folder a-very-long-…-harnesse" was cut mid-letter without its colon."""
    folder = tmp_path / ("a-very-long-folder-name-for-the-flight-harnesses-" * 3).rstrip("-")
    RecentFiles().add(_bench(folder))
    win = _window(qtbot)
    head = win.start_card.setup_head
    text = head.text()
    assert text.startswith("In the folder ") and text.endswith(":") and "…" in text
    assert head.fontMetrics().horizontalAdvance(text) <= win.start_card.setup_box.width()
    assert head.toolTip() == str(folder)


def test_the_setup_lines_are_even_and_a_broken_library_is_one_line(
    tmp_path: Path, qtbot: object
) -> None:
    """VIS3-15: rows with a button were taller than rows without; the JSON error filled three
    lines beside the button."""
    folder = tmp_path / "proj"
    _bench(folder)
    (folder / "config").mkdir()
    (folder / "config" / "library.json").write_text("{not json", encoding="utf-8")
    RecentFiles().add(folder / "bench.yml")
    win = _window(qtbot)
    card = win.start_card
    rows = [
        label.parentWidget()
        for _s, label, _b in card.setup_rows.values()
        if label.parentWidget().isVisibleTo(card)  # type: ignore[union-attr]
    ]
    assert len(rows) == 3
    assert len({r.height() for r in rows}) == 1  # type: ignore[union-attr]
    label = card.setup_rows["library"][1]
    assert label.text() == S.START_SETUP_LIBRARY_BAD
    assert label.heightForWidth(label.width()) <= label.fontMetrics().height() + 2  # one line
    assert label.toolTip().startswith(S.START_SETUP_LIBRARY_BAD + ": ")


ROOT = Path(__file__).resolve().parents[2]
FLATSAT = ROOT / "src" / "hds" / "examples" / "flatsat"


def _settle(ms: int = 400) -> None:
    """The clear button of a field fades in: wait in real time."""
    import time

    end = time.monotonic() + ms / 1000
    while time.monotonic() < end:
        QApplication.processEvents()
        time.sleep(0.02)


def test_the_clear_button_of_a_search_field_sits_inside_it(qtbot: object) -> None:
    """VIS3-11: the × of Go to, Find command, the manual search, the Library window and the Wires
    filter was 32 px tall at y=7 in a 32 px field: it touched the bottom border."""
    win = _window(qtbot)
    dialog = win.show_go_to()
    dialog.text.setEnabled(True)
    dialog.text.setText("abc")
    _settle()
    field = dialog.text
    buttons = [b for b in field.findChildren(QToolButton) if b.isVisible()]
    assert buttons
    for b in buttons:
        g = b.geometry()
        assert g.top() >= 1 and g.bottom() <= field.height() - 2, (g, field.height())
        assert abs(g.top() - (field.height() - 1 - g.bottom())) <= 1  # centred
    dialog.close()


def test_go_to_is_wide_enough_for_its_rows_and_names_its_file_column(
    tmp_path: Path, qtbot: object
) -> None:
    """VIS3-12: "Link IF-12 (SAS ↔ PCDU, Solar array inp…" lost the part that tells rows
    apart; the file column was wide for its header."""
    folder = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, folder)
    win = _window(qtbot)
    assert win.open_project(folder)
    dialog = win.show_go_to()
    assert dialog.results.headerItem().text(1) == S.GO_TO_WHERE == "File"
    dialog.text.setText("IF-12")
    QApplication.processEvents()
    item = dialog.results.topLevelItem(0)
    assert item is not None and item.text(0).startswith("Link IF-12")
    room = dialog.results.header().sectionSize(0) - dialog.results.iconSize().width() - 16
    assert dialog.results.fontMetrics().horizontalAdvance(item.text(0)) <= room
    screen = dialog.screen().availableGeometry()
    assert dialog.width() <= screen.width() * 3 // 4 + 1
    dialog.close()


def test_go_to_with_no_project_offers_the_ways_in(qtbot: object) -> None:
    """VIS3-13: the field had the focus and typing found nothing; now the field and list are
    greyed out and Open… and Block diagram… are buttons."""
    win = _window(qtbot)
    dialog = win.show_go_to()
    assert dialog.folder is None
    assert not dialog.text.isEnabled() and not dialog.results.isEnabled()
    assert dialog.ways_box.isVisibleTo(dialog)
    texts = [b.text() for b in dialog.way_buttons]
    assert texts == [
        win.actions_["open"].text().replace("&", ""),
        win.actions_["block_diagram"].text().replace("&", ""),
    ]
    assert dialog.focusWidget() is dialog.way_buttons[0] or not dialog.isActiveWindow()
    fired: list[str] = []
    win.actions_["block_diagram"].triggered.disconnect()
    win.actions_["block_diagram"].triggered.connect(lambda: fired.append("blocks"))
    dialog.way_buttons[1].click()
    _settle(50)
    assert fired == ["blocks"] and not dialog.isVisible()
