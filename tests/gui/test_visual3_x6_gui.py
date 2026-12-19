# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Visual audit 3, batch X6: the user manual window (code lines VIS3-18, pictures VIS3-19, a small
window VIS3-20), the full text of a Check finding (VIS3-21), long status messages (VIS3-23), the
Config window's buttons (VIS3-24) and the width of the Waive window (VIS3-26)."""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QTextCursor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from hds.gui import strings as S
from hds.gui.check_dialog import WAIVE_CHARS, CheckDialog, WaiveDialog
from hds.gui.commands import DocStore
from hds.gui.config_dialog import ConfigDialog
from hds.gui.main_window import MainWindow
from hds.gui.manual_window import PICTURE_SCALE, ManualWindow, PictureWindow

PAGES = (
    "GETTING_STARTED.md",
    "META_FORMAT.md",
    "CLI.md",
    "BLOCKS_FORMAT.md",
    "ECSS_RULES.md",
    "FAMILY_GROUPS.md",
)


@pytest.fixture
def manual(qtbot: object) -> ManualWindow:
    w = ManualWindow()
    qtbot.addWidget(w)  # type: ignore[attr-defined]
    w.resize(1008, 720)
    w.present()
    QApplication.processEvents()
    return w


def test_no_manual_page_scrolls_sideways(manual: ManualWindow) -> None:
    """VIS3-18: a sample drc line made GETTING_STARTED 1281 px wide in a 680 px view; ECSS_RULES
    and FAMILY_GROUPS showed a scroll bar for 1 px."""
    for page in PAGES:
        assert manual.show_topic(page), page
        QApplication.processEvents()
        bar = manual.page.horizontalScrollBar()
        assert not bar.isVisible(), (page, bar.maximum())


def test_a_click_on_a_picture_shows_it_at_its_real_size(manual: ManualWindow) -> None:
    """VIS3-19: the Workbench picture showed its text at about 5 px and nothing enlarged it."""
    assert manual.show_topic("GETTING_STARTED.md")
    page = manual.page
    assert page._pictures, "the Quick start has pictures"
    position, image = page._pictures[0]
    cursor = QTextCursor(page.document())
    cursor.setPosition(position)
    page.setTextCursor(cursor)
    page.ensureCursorVisible()
    QApplication.processEvents()
    rect = page.cursorRect(cursor)
    point = QPoint(rect.x() + 8, rect.top() + 8)
    assert page.picture_at(point.toPointF()) is not None
    QTest.mouseClick(page.viewport(), Qt.MouseButton.LeftButton, pos=point)
    QApplication.processEvents()
    shown = page.picture_window
    assert isinstance(shown, PictureWindow) and shown.isVisible()
    # half its pixels, as it was taken: the size of the real window
    assert shown.label.width() == round(image.width() / PICTURE_SCALE)
    assert shown.label.height() == round(image.height() / PICTURE_SCALE)
    shown.close()


def test_in_a_small_window_the_contents_give_way(manual: ManualWindow) -> None:
    """VIS3-20: at 520 x 420 the page was 190 px wide beside 260 px of contents."""
    manual.resize(520, 420)
    QApplication.processEvents()
    contents, page = manual.split.sizes()
    assert contents <= (contents + page) // 3 + 1
    assert page >= 2 * contents - 2


def test_the_check_window_shows_the_whole_text_of_the_selected_finding(qtbot: object) -> None:
    """VIS3-21: the R85 message was cut before its point in the column; only the tooltip had it."""
    message = (
        "PCDU J2 is the box connector of W203 and W204, both Flatsat: a box connector takes one "
        "plug, so only one of them can be mated"
    )
    finding = SimpleNamespace(
        rule_id="box-connector-shared",
        severity="warning",
        target="PCDU_J2",
        message=message,
        requirement="R85",
        fix="",
    )
    d = CheckDialog(DocStore())
    qtbot.addWidget(d)  # type: ignore[attr-defined]
    d.show()
    d.report = SimpleNamespace(findings=[finding], waived=[], not_checked=[])
    d._fill(d.report)
    assert not d.detail.isVisible()
    item = next(it for it in d.tree.findItems(message, Qt.MatchFlag.MatchRecursive, 2))
    d.tree.setCurrentItem(item)
    QApplication.processEvents()
    assert d.detail.isVisible() and d.detail.text() == message
    d.tree.clearSelection()
    assert not d.detail.isVisible()


def test_a_long_status_message_ends_in_an_ellipsis_left_of_the_fields(qtbot: object) -> None:
    """VIS3-23: "… IF-14 and IF-12 are marked as redunda4 blocks, 5 subsystems selected"."""
    win = MainWindow()
    qtbot.addWidget(win)  # type: ignore[attr-defined]
    win.resize(900, 600)
    win.show()
    win.status_fields.show()
    QApplication.processEvents()
    text = "The links IF-14 and IF-12 are marked as redundant with each other. " * 4
    win.show_message(text)
    QApplication.processEvents()
    bar = win.statusBar()
    assert bar.currentMessage() == " ".join(text.split())  # the whole message is kept
    shown = bar.shown_message()  # type: ignore[attr-defined]
    assert shown.endswith("…") and len(shown) < len(text)
    rect = bar.message_rect()  # type: ignore[attr-defined]
    assert bar.fontMetrics().horizontalAdvance(shown) <= rect.width()
    fields = win.status_fields
    if fields.isVisible() and fields.width() > 0:
        assert rect.right() < fields.mapTo(bar, QPoint(0, 0)).x()
    assert bar.toolTip() == bar.currentMessage()
    win.show_message("Saved.")
    assert bar.shown_message() == "Saved."  # type: ignore[attr-defined]


def test_the_config_window_has_close_alone_at_the_bottom(qtbot: object) -> None:
    """VIS3-24: Close stood between the folder row and the key editor, under an empty gap."""
    d = ConfigDialog()
    qtbot.addWidget(d)  # type: ignore[attr-defined]
    d.present()
    QApplication.processEvents()

    def y(w: object) -> int:
        return w.mapTo(d, QPoint(0, 0)).y()  # type: ignore[attr-defined]

    assert y(d.folder) < y(d.use_button) < y(d.key)  # the folder actions under the folder
    assert y(d.close_button) > y(d.library) and y(d.close_button) > y(d.set_button)
    assert y(d.use_button) == y(d.profile_button) == y(d.parts_button)
    assert y(d.close_button) > y(d.parts_button)
    assert not d.outcome.isVisible()  # an empty outcome leaves no gap
    d.outcome.setText("Wrote config/derating.json.")
    assert d.outcome.isVisibleTo(d)
    assert "…." not in S.LAST_IMPORT.format(file="parts.csv", sha="0123456789ab", more="")


def test_the_waive_window_is_wide_enough_for_a_rule_name(qtbot: object) -> None:
    """VIS3-26: 282 px wide; the reason field showed about 25 characters."""
    finding = SimpleNamespace(
        rule_id="box-connector-shared", target="PCDU_J3", message="m", severity="warning"
    )
    d = WaiveDialog(DocStore(), finding)
    qtbot.addWidget(d)  # type: ignore[attr-defined]
    d.present()
    QApplication.processEvents()
    chars = d.fontMetrics().averageCharWidth()
    assert WAIVE_CHARS >= 48
    assert d.width() >= chars * 48
